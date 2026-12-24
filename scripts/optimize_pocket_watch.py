"""Generate the optimal 1-Power-Plant + 3-Trade-Union Pocket Watch + Glassmakers complex."""

from __future__ import annotations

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
from anno_cad.optimizers.pocket_watch_factory import optimize_pocket_watch_complex


def main() -> None:
    db = AnnoDatabase()
    out_dir = ROOT / "outputs" / "factories"
    out_dir.mkdir(parents=True, exist_ok=True)

    print("=== Solving Pocket Watch Complex (1 Oil Power Plant + 3 Trade Unions) ===")
    layout, stats = optimize_pocket_watch_complex(
        num_trade_unions=3,
        tu_solve_time=15.0,
        max_warehouse_road_dist=32,
    )

    report = validate_layout(
        layout,
        db,
        required_radius_targets={"trade_union": ["clockmaker"]},
        check_non_overlapping_radius_kinds=["trade_union"],
        require_power_for_kinds=["clockmaker", "glassmaker"],
        require_warehouse_for_kinds=["clockmaker", "glassmaker"],
        coverage_mode="center",
        max_power_road_distance=71,
        max_warehouse_road_distance=32,
    )

    slug = "pocket_watch_3tu_1pp"
    png_path = render_layout_png(layout, report, out_dir / f"{slug}.png")
    ad_path = export_anno_designer(layout, out_dir / f"{slug}.ad")
    json_path = export_layout_json(layout, report, out_dir / f"{slug}.json")

    print(f"  Valid: {report.valid} (issues: {len(report.issues)})")
    for iss in report.issues[:10]:
        print(f"    [{iss.severity}] {iss.code}: {iss.message}")
    print(f"  Stats: {stats}")
    print(f"  Max Power Road Dist: {report.metrics['max_building_power_road_distance']} / 71")
    print(f"  Max Warehouse Road Dist: {report.metrics['max_factory_warehouse_road_distance']} / 24")
    print(f"  Trade Union Coverage: {report.metrics['coverage']}")
    print("  Production Summary (200% Electrified, before TU items):")
    print(json.dumps(report.production_summary, ensure_ascii=False, indent=2))
    print(f"  Saved: {png_path}, {ad_path}, {json_path}")


if __name__ == "__main__":
    main()
