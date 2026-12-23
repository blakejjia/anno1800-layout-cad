"""Unit tests for Anno 1800 CAD database, validator, and optimizer."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from anno_cad import AnnoDatabase, Layout, PlacedBuilding, PowerEntry, validate_layout


def test_database_loaded() -> None:
    db = AnnoDatabase()
    assert len(db.buildings) > 800
    assert len(db.factories) > 200
    assert len(db.products) > 250
    assert len(db.range_buildings) > 100

    th = db.get_building_by_guid(100415)
    assert th is not None
    assert th["width"] == 4 and th["height"] == 4 and th["influence_radius"] == 20.0

    po = db.get_building_by_guid(3741)
    assert po is not None
    assert po["width"] == 6 and po["height"] == 4 and po["influence_radius"] == 24.0


def test_validator_catches_overlap_and_disconnected_road() -> None:
    b1 = PlacedBuilding(id="A", kind="residence", x=0, y=0, width=3, height=3)
    b2 = PlacedBuilding(id="B", kind="residence", x=2, y=0, width=3, height=3)
    layout = Layout(name="bad", buildings=[b1, b2], roads={(0, -1), (10, 10)})
    rep = validate_layout(layout)
    assert not rep.valid
    codes = {i.code for i in rep.issues}
    assert "BUILDING_OVERLAP" in codes
    assert "DISCONNECTED_ROADS" in codes


def test_validator_passes_valid_mini_block() -> None:
    th = PlacedBuilding(id="TH", kind="town_hall", x=0, y=0, width=4, height=4, influence_radius=20.0)
    po = PlacedBuilding(id="PO", kind="post_office", x=4, y=-1, width=4, height=6, influence_radius=24.0)
    r1 = PlacedBuilding(id="R1", kind="residence", x=0, y=5, width=3, height=3)
    roads = {(x, 4) for x in range(0, 4)}
    layout = Layout(
        name="good",
        buildings=[th, po, r1],
        roads=roads,
        power_entries=[PowerEntry(x=0, y=4)],
    )
    rep = validate_layout(
        layout,
        required_radius_kinds=["town_hall", "post_office"],
        require_power_for_kinds=["residence", "town_hall", "post_office"],
        max_power_road_distance=71,
    )
    assert rep.valid, rep.issues
    assert rep.metrics["max_building_power_road_distance"] == 3


if __name__ == "__main__":
    test_database_loaded()
    test_validator_catches_overlap_and_disconnected_road()
    test_validator_passes_valid_mini_block()
    print("All CAD tests passed!")
