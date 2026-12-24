"""Generate optimal residential blueprints for all 4 Anno 1800 regional building systems:
1. Old World (also applies identically to Cape Trelawney)
2. New World (Town Hall + Post Office + Single-Side Power via New World Rising DLC)
3. Enbesa / Africa (Town Hall only; no Post Office, no Electricity)
4. The Arctic (Arctic Lodge R=15 + Arctic Post Office R=24 / road<=25; no Electricity)
"""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from anno_cad import (
    AnnoDatabase,
    export_anno_designer,
    export_layout_json,
    render_layout_png,
    validate_layout,
)
from anno_cad.optimizers import optimize_residential_block


def save_region_outputs(
    slug: str,
    layout,
    stats: dict,
    *,
    db: AnnoDatabase,
    required_radius_kinds: list[str],
    require_power: bool,
    out_dir: Path,
) -> dict:
    report = validate_layout(
        layout,
        db,
        required_radius_kinds=required_radius_kinds,
        require_power_for_kinds=["residence", *required_radius_kinds] if require_power else None,
        coverage_mode="center",
        max_power_road_distance=71,
    )
    png_path = render_layout_png(layout, report, out_dir / f"{slug}.png")
    ad_path = export_anno_designer(layout, out_dir / f"{slug}.ad")
    json_path = export_layout_json(layout, report, out_dir / f"{slug}.json")

    print(
        f"  [{slug}] Status={stats['status']} ({stats['wall_time_sec']}s) | "
        f"Residences={stats['residences']} | Roads={stats['road_tiles']} | "
        f"Valid={report.valid} | MaxPower={report.metrics['max_building_power_road_distance']}"
    )
    return {
        "slug": slug,
        "stats": stats,
        "valid": report.valid,
        "metrics": report.metrics,
        "files": {"png": png_path.name, "ad": ad_path.name, "json": json_path.name},
    }


def main() -> None:
    db = AnnoDatabase()
    out_dir = ROOT / "outputs" / "regions"
    out_dir.mkdir(parents=True, exist_ok=True)
    results = []

    # 1. Old World (& Cape Trelawney): Town Hall (R=20) + Post Office (4x6, R=24) + Single-Side Power
    print("=== 1/4: Old World / Cape Trelawney ===")
    ow_layout, ow_stats = optimize_residential_block(
        region="old_world",
        admin_type="town_hall",
        post_type="post_office",
        post_offset=(4, -1),
        post_rotated=True,
        require_power=True,
        max_power_distance=58,
        time_limit_seconds=50.0,
        residence_guid=1010347,
        residence_identifier="Residence_tier05",
        name="Old World & Cape Trelawney Optimal Residential",
    )
    results.append(
        save_region_outputs(
            "01_old_world_cape_trelawney",
            ow_layout,
            ow_stats,
            db=db,
            required_radius_kinds=["town_hall", "post_office"],
            require_power=True,
            out_dir=out_dir,
        )
    )

    # 2. New World: Identical footprint rules (Town Hall 4x4 R=20 + NW Post Office 4x6 R=24 + Single-Side Power <=71)
    # Remap GUIDs/identifiers to New World Obrero Residence (101255) & New World Post Office (3761)
    print("=== 2/4: New World ===")
    nw_layout = copy.deepcopy(ow_layout)
    nw_layout.name = "New World Optimal Residential (Town Hall + Post Office + Power)"
    nw_layout.metadata["region"] = "new_world"
    for b in nw_layout.buildings:
        if b.kind == "residence":
            b.guid = 101255
            b.identifier = "Residence_colony01_tier02"
        elif b.kind == "post_office":
            b.guid = 3761
            b.identifier = "Post office standalone Colony01"
    nw_stats = dict(ow_stats, region="new_world")
    results.append(
        save_region_outputs(
            "02_new_world",
            nw_layout,
            nw_stats,
            db=db,
            required_radius_kinds=["town_hall", "post_office"],
            require_power=True,
            out_dir=out_dir,
        )
    )

    # 3. Enbesa (Africa): Town Hall (R=20) only, NO Post Office, NO Electricity
    print("=== 3/4: Enbesa (Africa) ===")
    en_layout, en_stats = optimize_residential_block(
        region="enbesa",
        admin_type="town_hall",
        post_type=None,
        require_power=False,
        time_limit_seconds=45.0,
        residence_guid=114437,
        residence_identifier="Residence_colony02_tier02",
        name="Enbesa Optimal Residential (Town Hall R=20, No Post, No Power)",
    )
    results.append(
        save_region_outputs(
            "03_enbesa",
            en_layout,
            en_stats,
            db=db,
            required_radius_kinds=["town_hall"],
            require_power=False,
            out_dir=out_dir,
        )
    )

    # 4. The Arctic: Arctic Lodge (4x4, R=15) + Arctic Post Office (3x4, R=24, road<=25), NO Electricity
    print("=== 4/4: The Arctic ===")
    ar_layout, ar_stats = optimize_residential_block(
        region="arctic",
        admin_type="arctic_lodge",
        post_type="arctic_post_office",
        post_offset=(4, 0),
        post_rotated=True,
        require_power=False,
        max_road_distance_from_post=25,
        time_limit_seconds=30.0,
        residence_guid=112652,
        residence_identifier="Residence_arctic_tier02",
        name="The Arctic Optimal Residential (Arctic Lodge R=15 + Arctic Post Office)",
    )
    results.append(
        save_region_outputs(
            "04_arctic",
            ar_layout,
            ar_stats,
            db=db,
            required_radius_kinds=["arctic_lodge", "arctic_post_office"],
            require_power=False,
            out_dir=out_dir,
        )
    )

    summary_path = out_dir / "summary.json"
    summary_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nAll 4 regional blueprints saved to {out_dir}")


if __name__ == "__main__":
    main()
