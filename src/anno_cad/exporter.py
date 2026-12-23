"""Exporters for Anno Designer (.ad) and CAD JSON reports."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import Layout, ValidationReport

AD_COLORS: dict[str, dict[str, int]] = {
    "residence": {"A": 255, "R": 74, "G": 144, "B": 217},
    "town_hall": {"A": 255, "R": 245, "G": 166, "B": 35},
    "post_office": {"A": 255, "R": 46, "G": 204, "B": 113},
    "post_box": {"A": 255, "R": 39, "G": 174, "B": 96},
    "trade_union": {"A": 255, "R": 155, "G": 89, "B": 182},
    "power_plant": {"A": 255, "R": 231, "G": 76, "B": 60},
    "road": {"A": 255, "R": 180, "G": 180, "B": 180},
}


def export_anno_designer(layout: Layout, out_path: Path | str) -> Path:
    """Export layout to Anno Designer (.ad) JSON format."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    min_x, min_y, _, _ = layout.bounding_box()
    objects: list[dict[str, Any]] = []

    for rx, ry in sorted(layout.roads):
        objects.append({
            "Identifier": "Road",
            "Label": "",
            "Position": f"{rx - min_x},{ry - min_y}",
            "Size": "1,1",
            "Icon": None,
            "Template": "Road",
            "Color": AD_COLORS["road"],
            "Borderless": True,
            "Road": True,
            "Radius": 0,
            "InfluenceRange": 0,
        })

    for b in layout.buildings:
        objects.append({
            "Identifier": b.identifier or b.kind,
            "Label": b.label or b.id,
            "Position": f"{b.x - min_x},{b.y - min_y}",
            "Size": f"{b.width},{b.height}",
            "Icon": None,
            "Template": b.kind,
            "Color": AD_COLORS.get(b.kind, {"A": 255, "R": 180, "G": 180, "B": 180}),
            "Borderless": False,
            "Road": False,
            "Radius": b.influence_radius,
            "InfluenceRange": b.road_range,
        })

    ad_doc = {
        "FileVersion": 4,
        "LayoutVersion": "1.0.0.0",
        "Modified": "2026-12-23T00:00:00Z",
        "Objects": objects,
    }
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(ad_doc, f, ensure_ascii=False, indent=2)
    return out_path


def export_layout_json(
    layout: Layout,
    report: ValidationReport,
    out_path: Path | str,
) -> Path:
    """Export complete CAD layout and validation metrics as JSON."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    doc = {
        "name": layout.name,
        "metadata": layout.metadata,
        "valid": report.valid,
        "metrics": report.metrics,
        "issues": [
            {"severity": i.severity, "code": i.code, "message": i.message, "details": i.details}
            for i in report.issues
        ],
        "production_summary": report.production_summary,
        "power_entries": [
            {
                "x": pe.x,
                "y": pe.y,
                "road_type": pe.road_type,
                "max_range": pe.max_range,
                "lead_in_used": pe.lead_in_used,
            }
            for pe in layout.power_entries
        ],
        "buildings": [
            {
                "id": b.id,
                "kind": b.kind,
                "guid": b.guid,
                "identifier": b.identifier,
                "label": b.label,
                "x": b.x,
                "y": b.y,
                "width": b.width,
                "height": b.height,
                "influence_radius": b.influence_radius,
                "power_road_distance": report.building_power_distances.get(b.id),
            }
            for b in layout.buildings
        ],
        "roads": sorted([list(r) for r in layout.roads]),
    }
    with out_path.open("w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=2)
    return out_path
