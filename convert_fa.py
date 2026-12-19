import base64
import glob
import json
import os
import struct
import uuid
import zipfile

BONE_MAP = {
    "bipedHead": "head",
    "armorHead": "head",
    "bipedBody": "body",
    "armorBody": "body",
    "bipedRightArm": "right_arm",
    "armorRightArm": "right_arm",
    "bipedLeftArm": "left_arm",
    "armorLeftArm": "left_arm",
    "bipedRightLeg": "right_leg",
    "armorRightLeg": "right_leg",
    "bipedLeftLeg": "left_leg",
    "armorLeftLeg": "left_leg",
    "armorRightBoot": "right_foot",
    "armorLeftBoot": "left_foot",
}


def get_png_size(data: bytes):
  if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
    w, h = struct.unpack(">LL", data[16:24])
    return int(w), int(h)
  return 64, 64


def convert_geo_to_bbmodel(set_name: str, geo_data: dict, tex_bytes: bytes):
  geo_list = geo_data.get("minecraft:geometry", [])
  if not geo_list:
    return None

  geo = geo_list[0]
  desc = geo.get("description", {})
  tex_w = desc.get("texture_width", 64)
  tex_h = desc.get("texture_height", 64)
  real_w, real_h = get_png_size(tex_bytes)

  elements = []
  bone_entries = {}

  for bone in geo.get("bones", []):
    raw_name = bone.get("name", "")
    mapped_name = BONE_MAP.get(raw_name, raw_name)
    parent = bone.get("parent")
    if parent in BONE_MAP:
      parent = BONE_MAP[parent]

    bone_uuid = str(uuid.uuid4())
    children = []

    for idx, cube in enumerate(bone.get("cubes", [])):
      c_uuid = str(uuid.uuid4())
      origin = cube.get("origin", [0, 0, 0])
      size = cube.get("size", [0, 0, 0])
      # Перевод координат из Bedrock geo.json в формат Blockbench
      bb_from = [-(origin[0] + size[0]), origin[1], origin[2]]
      bb_to = [-origin[0], origin[1] + size[1], origin[2] + size[2]]

      uv = cube.get("uv", [0, 0])
      faces = {}
      if isinstance(uv, list):
        u, v = uv[0], uv[1]
        dx, dy, dz = size[0], size[1], size[2]
        faces = {
            "north": {"uv": [u + dz, v + dz, u + dz + dx, v + dz + dy], "texture": 0},
            "east": {"uv": [u, v + dz, u + dz, v + dz + dy], "texture": 0},
            "south": {"uv": [u + dz + dx + dz, v + dz, u + dz + dx + dz + dx, v + dz + dy], "texture": 0},
            "west": {"uv": [u + dz + dx, v + dz, u + dz + dx + dz, v + dz + dy], "texture": 0},
            "up": {"uv": [u + dz + dx, v + dz, u + dz, v], "texture": 0},
            "down": {"uv": [u + dz + dx + dx, v, u + dz + dx, v + dz], "texture": 0},
        }
      elif isinstance(uv, dict):
        for face_name in ["north", "east", "south", "west", "up", "down"]:
          f_info = uv.get(face_name)
          if f_info:
            f_uv = f_info.get("uv", [0, 0])
            f_size = f_info.get("uv_size", [0, 0])
            faces[face_name] = {
                "uv": [f_uv[0], f_uv[1], f_uv[0] + f_size[0], f_uv[1] + f_size[1]],
                "texture": 0,
            }

      elem = {
          "name": f"{mapped_name}_cube_{idx}",
          "box_uv": isinstance(uv, list),
          "rescale": False,
          "locked": False,
          "from": bb_from,
          "to": bb_to,
          "autouv": 0,
          "color": 0,
          "inflate": cube.get("inflate", 0),
          "origin": cube.get("pivot", bone.get("pivot", [0, 0, 0])),
          "rotation": cube.get("rotation", [0, 0, 0]),
          "faces": faces,
          "type": "cube",
          "uuid": c_uuid,
      }
      elements.append(elem)
      children.append(c_uuid)

    bone_entries[raw_name] = {
        "name": mapped_name,
        "origin": bone.get("pivot", [0, 0, 0]),
        "rotation": bone.get("rotation", [0, 0, 0]),
        "bedrock_binding": "",
        "color": 0,
        "uuid": bone_uuid,
        "export": True,
        "mirror_uv": False,
        "isOpen": True,
        "locked": False,
        "visibility": True,
        "autouv": 0,
        "parent": parent,
        "children": children,
    }

  # Сборка дерева outliner
  root_outliner = []
  for raw_name, entry in bone_entries.items():
    p_name = entry.pop("parent")
    node = {
        "name": entry["name"],
        "origin": entry["origin"],
        "rotation": entry["rotation"],
        "uuid": entry["uuid"],
        "export": True,
        "isOpen": True,
        "locked": False,
        "visibility": True,
        "autouv": 0,
        "children": entry["children"],
    }
    if p_name and p_name in bone_entries:
      bone_entries[p_name]["children"].append(node)
    else:
      root_outliner.append(node)

  b64_tex = base64.b64encode(tex_bytes).decode("utf-8")

  return {
      "meta": {
          "format_version": "4.10",
          "model_format": "bedrock",
          "box_uv": False,
      },
      "name": set_name,
      "model_identifier": f"geometry.{set_name}",
      "visible_box": [],
      "variable_placeholders": "",
      "variable_placeholder_buttons": [],
      "timeline_setups": [],
      "unhandled_root_fields": {},
      "resolution": {"width": tex_w, "height": tex_h},
      "elements": elements,
      "outliner": root_outliner,
      "textures": [
          {
              "path": f"{set_name}_armor.png",
              "name": f"{set_name}_armor.png",
              "folder": "",
              "namespace": "",
              "id": "0",
              "width": real_w,
              "height": real_h,
              "uv_width": tex_w,
              "uv_height": tex_h,
              "particle": False,
              "use_as_default": False,
              "layers_enabled": False,
              "sync_to_project": "",
              "render_mode": "default",
              "render_sides": "auto",
              "frame_time": 1,
              "frame_order_type": "loop",
              "frame_order": "",
              "frame_interpolate": False,
              "visible": True,
              "internal": True,
              "saved": True,
              "uuid": str(uuid.uuid4()),
              "source": f"data:image/png;base64,{b64_tex}",
          }
      ],
  }


def main():
  jars = glob.glob("**/*.jar", recursive=True)
  if not jars:
    raise FileNotFoundError("Не найден .jar файл мода в репозитории!")

  os.makedirs("output/bbmodels", exist_ok=True)
  os.makedirs("output/item_icons", exist_ok=True)
  os.makedirs("output/meta", exist_ok=True)

  with zipfile.ZipFile(jars[0], "r") as zf:
    names = zf.namelist()
    geo_files = [
        n for n in names
        if n.startswith("assets/fantasy_armor/geckolib/models/") and n.endswith("_armor.geo.json")
    ]

    for geo_path in sorted(geo_files):
      base = os.path.basename(geo_path)  # например hero_armor.geo.json
      set_name = base.replace("_armor.geo.json", "")
      tex_path = f"assets/fantasy_armor/textures/armor/{set_name}_armor.png"

      if tex_path not in names:
        print(f"Пропуск {set_name}: не найдена текстура {tex_path}")
        continue

      geo_data = json.loads(zf.read(geo_path).decode("utf-8"))
      tex_bytes = zf.read(tex_path)

      bbmodel = convert_geo_to_bbmodel(set_name, geo_data, tex_bytes)
      if bbmodel:
        out_file = f"output/bbmodels/{set_name}.bbmodel"
        with open(out_file, "w", encoding="utf-8") as f:
          json.dump(bbmodel, f, ensure_ascii=False, indent=2)
        print(f"Собран: {out_file}")

    # Выгружаем все 2D-иконки предметов и конфиги характеристик/переводов
    for n in names:
      if n.startswith("assets/fantasy_armor/textures/item/") and n.endswith(".png"):
        with open(f"output/item_icons/{os.path.basename(n)}", "wb") as f:
          f.write(zf.read(n))
      elif n in ("armor_defaults.json", "assets/fantasy_armor/lang/ru_ru.json", "assets/fantasy_armor/lang/en_us.json"):
        with open(f"output/meta/{os.path.basename(n)}", "wb") as f:
          f.write(zf.read(n))


if __name__ == "__main__":
  main()
