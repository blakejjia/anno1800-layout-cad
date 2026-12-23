"""Build unified Anno 1800 buildings, range buildings, products, factories, and items database.

Sources:
- data/raw/anno_designer/presets.json (AnnoDesigner/anno-designer v5.1)
- data/raw/params.js (NiHoel/Anno1800Calculator)
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
RAW_PRESETS = ROOT / "data" / "raw" / "anno_designer" / "presets.json"
RAW_PARAMS = ROOT / "data" / "raw" / "params.js"
OUT_DIR = ROOT / "data" / "processed"

# Verified in-game road-range overrides (Anno 1800 paved vs dirt road tile reach)
# Presets.json InfluenceRange sometimes uses legacy Anno Designer numbers; we store both
# raw preset values and verified in-game paved/dirt road reach where known.
VERIFIED_ROAD_RANGES: dict[int, dict[str, Any]] = {
    100780: {"dirt_road_range": 48, "paved_road_range": 71, "notes": "Oil Power Plant"},
    117547: {"dirt_road_range": 57, "paved_road_range": 85, "notes": "Gas-Fired Power Plant"},
}


def load_params_js(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    start = text.index("{")
    end = text.rindex("}") + 1
    return json.loads(text[start:end])


def extract_loc(loc_dict: dict[str, Any] | None, fallback: str = "") -> dict[str, str]:
    if not isinstance(loc_dict, dict):
        return {"en": fallback, "zh": fallback}
    en = loc_dict.get("eng") or loc_dict.get("english") or fallback
    zh = (
        loc_dict.get("chinese")
        or loc_dict.get("chs")
        or loc_dict.get("zh")
        or en
    )
    return {"en": str(en), "zh": str(zh)}


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Parse presets.json (Anno 1800 buildings)
    with RAW_PRESETS.open(encoding="utf-8") as f:
        presets_raw = json.load(f)

    seen_keys: set[tuple[Any, str]] = set()
    buildings: list[dict[str, Any]] = []
    range_buildings: list[dict[str, Any]] = []

    for b in presets_raw.get("Buildings", []):
        if "Anno 1800" not in b.get("Header", ""):
            continue
        # Skip duplicate cosmetic roof color variants of residences
        faction = b.get("Faction", "")
        if "RoofColDef" in faction or "DefColFace" in faction:
            continue

        guid = b.get("Guid")
        identifier = b.get("Identifier", "")
        dedup_key = (guid, identifier)
        if dedup_key in seen_keys:
            continue
        seen_keys.add(dedup_key)

        blocker = b.get("BuildBlocker") or {}
        width = int(blocker.get("x", 0) or 0)
        height = int(blocker.get("z", 0) or 0)
        radius = float(b.get("InfluenceRadius", 0.0) or 0.0)
        road_range = float(b.get("InfluenceRange", 0.0) or 0.0)
        loc = extract_loc(b.get("Localization"), fallback=identifier)

        entry: dict[str, Any] = {
            "guid": guid,
            "identifier": identifier,
            "name_en": loc["en"],
            "name_zh": loc["zh"],
            "faction": faction,
            "group": b.get("Group", ""),
            "template": b.get("Template", ""),
            "width": width,
            "height": height,
            "influence_radius": radius,
            "preset_road_range": road_range,
            "is_road": bool(b.get("Road", False)),
            "icon_file": b.get("IconFileName"),
        }
        if guid in VERIFIED_ROAD_RANGES:
            entry["verified_road_range"] = VERIFIED_ROAD_RANGES[guid]

        buildings.append(entry)
        if radius > 0 or road_range > 0 or guid in VERIFIED_ROAD_RANGES:
            range_buildings.append(entry)

    # 2. Parse params.js (production chains, products, items, population)
    params = load_params_js(RAW_PARAMS)

    region_map = {
        r["guid"]: extract_loc(r.get("locaText"), r.get("name", ""))
        for r in params.get("regions", [])
    }
    workforce_map = {
        w["guid"]: extract_loc(w.get("locaText"), w.get("name", ""))
        for w in params.get("workforce", [])
    }

    products: dict[str, dict[str, Any]] = {}
    for p in params.get("products", []):
        loc = extract_loc(p.get("locaText"), p.get("name", ""))
        products[str(p["guid"])] = {
            "guid": p["guid"],
            "name": p.get("name", ""),
            "name_en": loc["en"],
            "name_zh": loc["zh"],
        }

    # Build quick lookup from guid -> building footprint from presets
    preset_by_guid: dict[int, dict[str, Any]] = {}
    for b in buildings:
        if b["guid"] is not None and b["guid"] not in preset_by_guid:
            preset_by_guid[int(b["guid"])] = b

    factories: list[dict[str, Any]] = []
    for fac in params.get("factories", []):
        guid = fac["guid"]
        loc = extract_loc(fac.get("locaText"), fac.get("name", ""))
        tpmin = float(fac.get("tpmin", 0.0) or 0.0)
        cycle_sec = round(60.0 / tpmin, 4) if tpmin > 0 else None

        inputs = []
        for inp in fac.get("inputs", []) or []:
            pg = inp.get("Product")
            amt = float(inp.get("Amount", 1.0) or 1.0)
            pinfo = products.get(str(pg), {})
            inputs.append({
                "product_guid": pg,
                "product_en": pinfo.get("name_en", str(pg)),
                "product_zh": pinfo.get("name_zh", str(pg)),
                "amount_per_cycle": amt,
                "tons_per_min": round(amt * tpmin, 6),
            })

        outputs = []
        for out in fac.get("outputs", []) or []:
            pg = out.get("Product")
            amt = float(out.get("Amount", 1.0) or 1.0)
            pinfo = products.get(str(pg), {})
            outputs.append({
                "product_guid": pg,
                "product_en": pinfo.get("name_en", str(pg)),
                "product_zh": pinfo.get("name_zh", str(pg)),
                "amount_per_cycle": amt,
                "tons_per_min": round(amt * tpmin, 6),
            })

        maintenances = []
        for m in fac.get("maintenances", []) or []:
            pg = m.get("Product")
            amt = float(m.get("Amount", 0.0) or 0.0)
            wf = workforce_map.get(pg)
            label_en = wf["en"] if wf else products.get(str(pg), {}).get("name_en", str(pg))
            label_zh = wf["zh"] if wf else products.get(str(pg), {}).get("name_zh", str(pg))
            maintenances.append({
                "guid": pg,
                "name_en": label_en,
                "name_zh": label_zh,
                "amount": amt,
            })

        preset = preset_by_guid.get(int(guid))
        reg = region_map.get(fac.get("region"), {"en": "", "zh": ""})
        factories.append({
            "guid": guid,
            "name": fac.get("name", ""),
            "name_en": loc["en"],
            "name_zh": loc["zh"],
            "region_guid": fac.get("region"),
            "region_en": reg["en"],
            "region_zh": reg["zh"],
            "width": preset["width"] if preset else None,
            "height": preset["height"] if preset else None,
            "tpmin": tpmin,
            "cycle_seconds": cycle_sec,
            "inputs": inputs,
            "outputs": outputs,
            "maintenances": maintenances,
            "modules_limit": fac.get("modulesLimit"),
            "modules_size": fac.get("modulesSize"),
            "has_tractor_module": fac.get("module") is not None,
            "has_fertilizer_module": fac.get("fertilizerModule") is not None,
            "dlcs": fac.get("dlcs", []),
        })

    items: list[dict[str, Any]] = []
    for it in params.get("items", []):
        loc = extract_loc(it.get("locaText"), it.get("name", ""))
        items.append({
            "guid": it["guid"],
            "name": it.get("name", ""),
            "name_en": loc["en"],
            "name_zh": loc["zh"],
            "factories": it.get("factories", []),
            "productivity_upgrade": it.get("productivityUpgrade", 0),
            "workforce_modifier": it.get("workforceModifierInPercent", 0),
            "additional_outputs": it.get("additionalOutputs", []),
            "replace_inputs": it.get("replaceInputs", []),
            "input_amount_upgrade": it.get("inputAmountUpgrade", []),
        })

    power_plants: list[dict[str, Any]] = []
    for pp in params.get("powerPlants", []):
        loc = extract_loc(pp.get("locaText"), pp.get("name", ""))
        preset = preset_by_guid.get(int(pp["guid"]))
        power_plants.append({
            "guid": pp["guid"],
            "name": pp.get("name", ""),
            "name_en": loc["en"],
            "name_zh": loc["zh"],
            "region_guid": pp.get("region"),
            "width": preset["width"] if preset else None,
            "height": preset["height"] if preset else None,
            "tpmin": pp.get("tpmin"),
            "inputs": pp.get("inputs", []),
            "maintenances": pp.get("maintenances", []),
            "verified_road_range": VERIFIED_ROAD_RANGES.get(int(pp["guid"])),
        })

    def dump(name: str, obj: Any) -> None:
        out_path = OUT_DIR / name
        with out_path.open("w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
        print(f"Wrote {out_path.name}: {len(obj)} records")

    dump("buildings.json", buildings)
    dump("range_buildings.json", range_buildings)
    dump("products.json", products)
    dump("factories.json", factories)
    dump("items.json", items)
    dump("power_plants.json", power_plants)


if __name__ == "__main__":
    main()
