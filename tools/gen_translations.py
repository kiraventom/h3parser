"""Собрать data/translations.json из двух установок одной версии HotA.

python3 tools/gen_translations.py /path/to/English /path/to/Russian
Нужны Data/HotA_lng.lod и HotA.dat. Проверено на HotA 1.8.1.
"""

import argparse
import csv
import io
import json
from pathlib import Path
import re
import struct
import zlib

DATA = Path(__file__).resolve().parents[1] / "data"
# При совпадении английских названий приоритет у первой таблицы.
TABLES = """HOTRAITS HCTRAITS TOWNTYPE ARTRAITS SSTRAITS SPTRAITS CRTRAITS
PRISKILL RESTYPES SKILLLEV PLCOLORS TERRNAME MINENAME CRBANKS CRGEN1 CRGEN4
DWELLING BLDGNEUT BLDGSPEC GARRISON OBJNAMES ARTSLOTS TOWNNAME""".split()


def read_lod(root):
    data = (root / "Data/HotA_lng.lod").read_bytes()
    tables = {}
    for i in range(struct.unpack_from("<I", data, 8)[0]):
        name, start, size, _, packed = struct.unpack_from("<16s4I", data, 92 + i * 32)
        name = name.split(b"\0")[0].decode("ascii").upper().removesuffix(".TXT")
        if name in TABLES:
            raw = data[start:start + (packed or size)]
            if packed:
                raw = zlib.decompress(raw)
            # Описания содержат переводы строк внутри кавычек.
            tables[name] = list(csv.reader(io.StringIO(raw.decode("cp1251")), delimiter="\t"))
    return tables


def read_dat(root):
    data = (root / "HotA.dat").read_bytes()
    magic, version, count = struct.unpack_from("<4sII", data)
    if (magic, version) != (b"HDAT", 2):
        raise ValueError("Ожидался HotA.dat версии HDAT 2")
    # Между записями есть блоки двоичных параметров разного размера.
    # Заголовок записи содержит ключ, путь .str (либо пустой) и число строк.
    header = rb"(.)\0\0\0([A-Za-z_]+\d+)(.)\0\0\0([ -~]*)\x09\0\0\0"
    records = {}
    for match in re.finditer(header, data, re.DOTALL):
        n, key, m, path = match.groups()
        if len(key) != n[0] or len(path) != m[0]:
            continue
        pos = match.end()
        fields = []
        for _ in range(9):
            size, = struct.unpack_from("<I", data, pos)
            pos += 4
            fields.append(data[pos:pos + size].decode("cp1251"))
            pos += size
        records[key.decode()] = fields
    if len(records) != count:
        raise ValueError(f"{root}/HotA.dat: найдено {len(records)} из {count} записей")
    return records


def dat_names(key, fields):
    kind = key.rstrip("0123456789")
    if kind == "monst":
        return fields[3:5]
    if kind == "hero":
        return [fields[6]]
    if kind in ("class", "crbank", "art", "secskill", "spell", "store",
                "actobj", "picobj", "impobj", "captobj", "observtow", "cyard", "subterr"):
        return [fields[1]]
    if kind == "terrain":
        return fields[7].splitlines()[:1]
    if kind == "casrndname":
        return [fields[1], *fields[7].splitlines()]
    if kind in ("casdwcost", "casspcost", "newdwellings", "objects"):
        return fields[7].splitlines()
    if kind in ("decorobjs", "puzobjs", "twowaymonol", "onewaymonol"):
        return fields[8].splitlines()
    if kind == "borderguard":
        return fields[:5]
    if kind == "firebrdhorde":
        return [fields[5]]
    return []


def aligned(key, left, right):
    if len(left) != len(right):
        raise ValueError(f"{key}: разное число строк EN и RU")
    return zip(left, right)


def generate(en, ru):
    result = {}

    def add(src, dst):
        src, dst = src.strip(), dst.strip()
        if (src and not src.startswith(("#", "NOT USED", "Not Used", "Unused"))
                and re.search("[А-Яа-яЁё]", dst)):
            result.setdefault(src, dst)

    english, russian = read_lod(en), read_lod(ru)
    for name in TABLES:
        for left, right in aligned(name, english[name], russian[name]):
            if not left or not right or left[0] == "Name":
                continue
            if name == "SPTRAITS" and len(left) < 30:
                continue
            if name == "SPTRAITS" and left[0] in {
                "Air Elemental", "Fire Elemental", "Water Elemental", "Earth Elemental"
            }:
                # В игре одно имя у заклинания и существа, а переводы разные.
                add("Summon " + left[0], right[0])
            else:
                add(left[0], right[0])
            if name == "CRTRAITS" and len(left) > 1:
                add(left[1], right[1])

    english, russian = read_dat(en), read_dat(ru)
    if english.keys() != russian.keys():
        raise ValueError("Разные наборы записей в HotA.dat")
    for key, fields in english.items():
        for src, dst in aligned(key, dat_names(key, fields), dat_names(key, russian[key])):
            add(src, dst)
    # В таблицах парсера и атласах есть варианты написания из других источников.
    result["Spellbook"] = result["Spell Book"]
    for element in ("Fire", "Air", "Earth", "Water"):
        result["Tome of " + element] = result[f"Tome of {element} Magic"]
    for element in ("Earth", "Water"):
        result["Protection from " + element] = result["Prot. from " + element]
    for resource in ("Wood", "Mercury", "Ore", "Sulfur", "Crystal", "Gems", "Gold"):
        result[resource.lower()] = result[resource]
    result["gem"] = result["Gems"]  # Gem — имя героя
    # Group specialties use broader terms than the individual creature names.
    result.update({"Dendroids": "Дендроиды", "Dragons": "Драконы", "Elves": "Эльфы",
                   "Gargoyles": "Гаргульи", "Golems": "Големы", "Speed": "Скорость",
                   "Inferno (spell)": result["Inferno"]})
    result["Import folder"] = "Открыть папку"
    sprites = json.loads((DATA / "object_sprites.json").read_text(encoding="utf-8"))
    for item in sprites["names"].values():
        add(item["en"], item["ru"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("english", type=Path)
    parser.add_argument("russian", type=Path)
    args = parser.parse_args()
    names = generate(args.english, args.russian)
    output = DATA / "translations.json"
    output.write_text(json.dumps(names, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                      encoding="utf-8")
    print(f"{output}: {len(names)}")
