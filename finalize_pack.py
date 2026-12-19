import json
import os
import re
import zipfile
import glob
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
  # Поиск характеристик сета и части в armor_defaults.json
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

def main():
  jars = glob.glob("**/*.jar", recursive=True)
  if not jars:
    raise FileNotFoundError("Не найден .jar файл мода в репозитории!")
  if not os.path.exists("armors.zip"):
    raise FileNotFoundError("Загрузите armors.zip от CraftEngine Toolbox в корень репозитория!")

  ru_lang, defaults, icons = load_jar_data(jars[0])
  os.makedirs("final_pack", exist_ok=True)

  with zipfile.ZipFile("armors.zip", "r") as zin:
    zin.extractall("final_pack")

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
    mod_part, slot_name, dur_mult = PIECE_MAP[matched_suffix]
    mod_item_key = f"{set_name}_{mod_part}"

    # 1. Русское название из мода
    lang_key = f"item.fantasy_armor.{mod_item_key}"
    ru_name = ru_lang.get(lang_key)
    data_sec = item_cfg.setdefault("data", {})
    if ru_name:
      data_sec["item_name"] = f"<!i>{ru_name}"

    # 2. Характеристики защиты и прочности из armor_defaults.json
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

    # 3. 2D-иконка из мода (для частей без 3D-модели предмета, т.е. нагрудник/поножи/ботинки)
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

  print("Готово! Финальный пак собран в папке final_pack/")

if __name__ == "__main__":
  main()
