import glob
import json
import os
import shutil
import zipfile
import yaml

PIECE_MAP = {
    "head_piece": ("helmet", "head", 11),
    "chest_piece": ("chestplate", "chest", 16),
    "legs_piece": ("leggings", "legs", 15),
    "feet_piece": ("boots", "feet", 13),
}

def load_jar_data(jar_path: str):
  with zipfile.ZipFile(jar_path, "r") as zf:
    names = zf.namelist()
    ru_lang = {}
    if "assets/fantasy_armor/lang/ru_ru.json" in names:
      ru_lang = json.loads(zf.read("assets/fantasy_armor/lang/ru_ru.json").decode("utf-8"))

    defaults = {}
    if "armor_defaults.json" in names:
      defaults = json.loads(zf.read("armor_defaults.json").decode("utf-8"))

    icons = {}
    for n in names:
      if n.startswith("assets/fantasy_armor/textures/item/") and n.endswith(".png") and not n.endswith("_overlay.png"):
        icons[os.path.basename(n)] = zf.read(n)

  return ru_lang, defaults, icons

def extract_stats(defaults: dict, set_name: str, mod_part: str):
  set_data = defaults.get(set_name) or defaults.get(f"{set_name}_armor") or {}
  if not isinstance(set_data, dict):
    return {}
  part_data = set_data.get(mod_part) or set_data.get("pieces", {}).get(mod_part) or {}
  if not isinstance(part_data, dict):
    return {}

  stats = {}
  for key in ("armor", "armor_toughness", "knockback_resistance", "durability", "max_damage"):
    if key in part_data and part_data[key] is not None:
      stats[key] = part_data[key]
  return stats

def install_1_21_11_shaders(base_dir: str):
  rp_dir = os.path.join(base_dir, "resourcepack")
  target_shaders = os.path.join(rp_dir, "assets", "minecraft", "shaders")
  os.makedirs(target_shaders, exist_ok=True)

  # 1. Копируем базовые include-библиотеки и core-шейдеры из 1_21_6
  ov_base = os.path.join(rp_dir, "armor3d_shader_overlay_1_21_6", "assets", "minecraft", "shaders")
  if os.path.exists(ov_base):
    shutil.copytree(ov_base, target_shaders, dirs_exist_ok=True)

  # 2. Перезаписываем entity.fsh / entity.vsh версией под Minecraft 1.21.11 (26_1)
  ov_26_1 = os.path.join(rp_dir, "armor3d_shader_overlay_26_1", "assets", "minecraft", "shaders")
  if os.path.exists(ov_26_1):
    shutil.copytree(ov_26_1, target_shaders, dirs_exist_ok=True)

def main():
  jars = glob.glob("**/*.jar", recursive=True)
  if not jars:
    raise FileNotFoundError("Не найден .jar файл мода в репозитории!")
  if not os.path.exists("armors.zip"):
    raise FileNotFoundError("Загрузите armors.zip от CraftEngine Toolbox в корень репозитория!")

  ru_lang, defaults, icons = load_jar_data(jars[0])
  if os.path.exists("final_pack"):
    shutil.rmtree("final_pack")
  os.makedirs("final_pack", exist_ok=True)

  with zipfile.ZipFile("armors.zip", "r") as zin:
    zin.extractall("final_pack")

  # Автоматически подключаем шейдеры 3D-брони под 1.21.11
  install_1_21_11_shaders("final_pack")

  yml_path = os.path.join("final_pack", "configuration", "item_generated.yml")
  with open(yml_path, "r", encoding="utf-8") as f:
    config = yaml.safe_load(f) or {}

  items = config.get("items", {})
  icon_tex_dir = os.path.join("final_pack", "resourcepack", "assets", "armor3d", "textures", "item")
  item_def_dir = os.path.join("final_pack", "resourcepack", "assets", "armor3d", "items")
  item_model_dir = os.path.join("final_pack", "resourcepack", "assets", "armor3d", "models", "item")
  os.makedirs(icon_tex_dir, exist_ok=True)
  os.makedirs(item_def_dir, exist_ok=True)
  os.makedirs(item_model_dir, exist_ok=True)

  for full_id, item_cfg in items.items():
    if ":" not in full_id or not isinstance(item_cfg, dict):
      continue
    ns, raw_id = full_id.split(":", 1)

    matched_suffix = None
    for ce_suffix in PIECE_MAP:
      if raw_id.endswith(f"_{ce_suffix}"):
        matched_suffix = ce_suffix
        break
    if not matched_suffix:
      continue

    set_name = raw_id[: -(len(matched_suffix) + 1)]
    mod_part, slot_name, _ = PIECE_MAP[matched_suffix]
    mod_item_key = f"{set_name}_{mod_part}"

    lang_key = f"item.fantasy_armor.{mod_item_key}"
    ru_name = ru_lang.get(lang_key)
    data_sec = item_cfg.setdefault("data", {})
    if ru_name:
      data_sec["item_name"] = f"<!i>{ru_name}"

    stats = extract_stats(defaults, set_name, mod_part)
    durability = stats.get("durability") or stats.get("max_damage")
    if durability:
      data_sec["max_damage"] = int(durability)

    modifiers = []
    if stats.get("armor"):
      modifiers.append({
          "type": "minecraft:armor",
          "amount": float(stats["armor"]),
          "operation": "add_value",
          "slot": slot_name,
      })
    if stats.get("armor_toughness"):
      modifiers.append({
          "type": "minecraft:armor_toughness",
          "amount": float(stats["armor_toughness"]),
          "operation": "add_value",
          "slot": slot_name,
      })
    if stats.get("knockback_resistance"):
      modifiers.append({
          "type": "minecraft:knockback_resistance",
          "amount": float(stats["knockback_resistance"]),
          "operation": "add_value",
          "slot": slot_name,
      })
    if modifiers:
      data_sec["attribute_modifiers"] = modifiers

    icon_filename = f"{mod_item_key}.png"
    if icon_filename in icons and "item_model" not in item_cfg:
      with open(os.path.join(icon_tex_dir, icon_filename), "wb") as f:
        f.write(icons[icon_filename])

      model_id = f"{mod_item_key}_icon"
      item_cfg["item_model"] = f"{ns}:{model_id}"

      with open(os.path.join(item_def_dir, f"{model_id}.json"), "w", encoding="utf-8") as f:
        json.dump({"model": {"type": "minecraft:model", "model": f"{ns}:item/{model_id}"}}, f, indent=2)

      with open(os.path.join(item_model_dir, f"{model_id}.json"), "w", encoding="utf-8") as f:
        json.dump(
            {"parent": "minecraft:item/generated", "textures": {"layer0": f"{ns}:item/{mod_item_key}"}},
            f,
            indent=2,
        )

  with open(yml_path, "w", encoding="utf-8") as f:
    yaml.safe_dump(config, f, allow_unicode=True, sort_keys=False)

  print("Готово! Финальный пак с шейдерами 1.21.11 собран в final_pack/")

if __name__ == "__main__":
  main()
