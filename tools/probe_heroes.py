#!/usr/bin/env python3
"""Разовая проба: сверка записи героя HotA с h3sed."""
import sys, os, struct, glob
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gm1parse
from gm1map import parse_save

SAVES = "examples/saves/old"

# Смещения полей в записи героя HotA 44.9 (1159 байт, пустая биография).
# Установлены по коду h3save-parser и ПРОВЕРЕНЫ здесь значениями с h3sed.
H = {
    "x": 0, "y": 2, "z": 4, "is_visible": 6, "mixed_pos": 7,
    "owner": 26, "patrol_radius": 27, "morale": 28, "luck": 29,
    "backpack_count": 30, "hero_id": 36, "hero_class": 37, "picture": 38,
    "facing": 41, "level_seed": 43,
    "dest_x": 45, "dest_y": 49, "move_max": 53, "move": 57,
    "exp": 61, "sec_skills": 65,
    "army_types": 139, "army_counts": 167, "name": 195,
    "skill_slots": 208, "skill_levels": 236,
    "primary": 264, "spells_learned": 268, "spells_available": 338,
    "artifacts_body": 408, "backpack": 560,
}


def decode(rec):
    x, y, z = struct.unpack_from("<3h", rec, H["x"])
    d = {"x": x, "y": y, "z": z, "visible": rec[H["is_visible"]],
         "owner": rec[H["owner"]], "hero_id": rec[H["hero_id"]],
         "hero_class": rec[H["hero_class"]],
         "move_max": struct.unpack_from("<I", rec, H["move_max"])[0],
         "move": struct.unpack_from("<I", rec, H["move"])[0],
         "exp": struct.unpack_from("<I", rec, H["exp"])[0],
         "sec_skills": struct.unpack_from("<I", rec, H["sec_skills"])[0],
         "spell_points": struct.unpack_from("<H", rec, H["spell_points"])[0],
         "level": struct.unpack_from("<H", rec, H["level"])[0],
         "army": [(struct.unpack_from("<i", rec, H["army_types"] + 4 * i)[0],
                   struct.unpack_from("<i", rec, H["army_counts"] + 4 * i)[0])
                  for i in range(7)],
         "name": rec[H["name"]:H["name"] + 13].split(b"\0")[0].decode("cp1251", "replace"),
         "primary": list(rec[H["primary"]:H["primary"] + 4]),
         "skills": [(rec[H["skill_slots"] + i], rec[H["skill_levels"] + i])
                    for i in range(28) if rec[H["skill_slots"] + i]],
         "spells": [i for i in range(70) if rec[H["spells_learned"] + i]],
         "artifacts": [(struct.unpack_from("<I", rec, H["artifacts_body"] + 8 * i)[0],
                        struct.unpack_from("<I", rec, H["artifacts_body"] + 8 * i + 4)[0])
                       for i in range(19)],
         "backpack": [(struct.unpack_from("<I", rec, H["backpack"] + 8 * i)[0],
                       struct.unpack_from("<I", rec, H["backpack"] + 8 * i + 4)[0])
                      for i in range(64)],
         }
    return d


H["spell_points"] = 131
H["level"] = 133


def main():
    bad = {}
    tot = 0
    onmap = 0
    for f in sorted(glob.glob(os.path.join(SAVES, "*.GM1")))[:3]:
        r = parse_save(f)
        raw = r["raw"]
        hs = r["heroes"]
        owners = raw[r["owners_offset"]:r["owners_offset"] + 198]
        heroes, err = gm1parse.parse_heroes(f)
        print(os.path.basename(f), "h3sed:", err or "ok")
        for slot in range(198):
            rec = raw[hs["offset"] + slot * hs["size"]:][:hs["size"]]
            d = decode(rec)
            tot += 1
            if d["hero_id"] != slot:
                bad.setdefault("hero_id", []).append((slot, d["hero_id"]))
            if d["owner"] != owners[slot]:
                bad.setdefault("owner", []).append((slot, d["owner"], owners[slot]))
            if d["x"] >= 0:
                onmap += 1
            if d["move_max"] not in (0, 1560):
                bad.setdefault("move_max", []).append((slot, d["move_max"]))
        # сверка армий и координат с h3sed
        by_coord = {(d["x"], d["y"], d["z"]): d for d in
                    (decode(raw[hs["offset"] + s * hs["size"]:][:hs["size"]])
                     for s in range(198)) if d["x"] >= 0}
        for h in heroes:
            if not (h["on_map"] and h["name"]):
                continue
            d = by_coord.get((h["x"], h["y"], h["z"]))
            if d is None:
                bad.setdefault("coord", []).append((h["x"], h["y"], h["z"]))
                continue
            ours = [(t, c) for t, c in d["army"] if t != -1 and c]
            theirs = [(a["name"], a["count"]) for a in h["army"]]
            if len(ours) != len(theirs):
                bad.setdefault("army_len", []).append((d["name"], ours, theirs))
        print(" slots", tot, "on map", onmap)
    for k, v in bad.items():
        print(k, len(v), v[:4])


if __name__ == "__main__":
    main()
