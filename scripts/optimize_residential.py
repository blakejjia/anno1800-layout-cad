"""Run the Anno 1800 Residential Block Optimizer (Town Hall + Post Office/Box + Single-Side Power)."""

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
from anno_cad.optimizers import optimize_residential_block


def run_scenario(
    slug: str,
    title: str,
    *,
    post_type: str,
    post_offset: tuple[int, int] | None,
    post_rotated: bool,
    max_power_distance: int,
    time_limit_seconds: float,
) -> dict:
    db = AnnoDatabase()
    out_dir = ROOT / "outputs" / "residential_th_post_power"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"\n=== Running scenario: {slug} (time_limit={time_limit_seconds}s) ===")
    layout, stats = optimize_residential_block(
        post_type=post_type,
        post_offset=post_offset,
        post_rotated=post_rotated,
        max_power_distance=max_power_distance,
        time_limit_seconds=time_limit_seconds,
        name=title,
    )

    required_kinds = ["town_hall", post_type]
    report = validate_layout(
        layout,
        db,
        required_radius_kinds=required_kinds,
        require_power_for_kinds=["residence", "town_hall", post_type],
        coverage_mode="center",
        max_power_road_distance=71,
    )

    png_path = render_layout_png(layout, report, out_dir / f"{slug}.png", title=title)
    ad_path = export_anno_designer(layout, out_dir / f"{slug}.ad")
    json_path = export_layout_json(layout, report, out_dir / f"{slug}.json")

    print(f"  Status: {stats['status']} ({stats['wall_time_sec']}s)")
    print(f"  Residences: {stats['residences']} (LP/CP upper bound: {stats['upper_bound_residences']})")
    print(f"  Road tiles: {stats['road_tiles']}")
    print(f"  CAD Valid: {report.valid} (issues: {len(report.issues)})")
    print(f"  Max House Power Road Dist: {report.metrics['max_building_power_road_distance']} / 71")
    print(f"  Outputs: {png_path.name}, {ad_path.name}, {json_path.name}")

    return {
        "slug": slug,
        "stats": stats,
        "valid": report.valid,
        "metrics": report.metrics,
    }


def main() -> None:
    results = []
    # Scenario 1: Full Town Hall (R=20) + Post Office (4x6, R=24, placed right next to TH at (4,-1))
    # Post Office center (6,2) is distance 4.0 from TH center (2,2), so R=24 covers 100% of TH R=20!
    results.append(
        run_scenario(
            "th_post_office_optimal",
            "Anno 1800 Optimal Residential: Town Hall (R=20) + Post Office (R=24) + Single-Side Power",
            post_type="post_office",
            post_offset=(4, -1),
            post_rotated=True,
            max_power_distance=58,
            time_limit_seconds=45.0,
        )
    )

    # Scenario 2: Compact Post Box (1x1, R=12) + Town Hall (R=20) + Single-Side Power
    # Useful if player wants a smaller mailbox-only sub-block
    results.append(
        run_scenario(
            "th_post_box_optimal",
            "Anno 1800 Optimal Residential: Town Hall (R=20) + Post Box (R=12) + Single-Side Power",
            post_type="post_box",
            post_offset=(4, 1),
            post_rotated=False,
            max_power_distance=40,
            time_limit_seconds=20.0,
        )
    )

    summary_path = ROOT / "outputs" / "residential_th_post_power" / "summary.json"
    summary_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved summary to {summary_path}")


if __name__ == "__main__":
    main()
