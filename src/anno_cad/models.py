"""Core CAD data models for Anno 1800 layouts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PlacedBuilding:
    """A single placed building on the discrete 2D integer grid."""

    id: str
    kind: str  # e.g. 'residence', 'town_hall', 'post_office', 'post_box', 'power_plant', 'factory'
    x: int
    y: int
    width: int
    height: int
    guid: int | None = None
    identifier: str = ""
    label: str = ""
    influence_radius: float = 0.0
    road_range: float = 0.0
    requires_road: bool = True
    productivity_multiplier: float = 1.0  # e.g. 2.0 when electrified

    @property
    def center(self) -> tuple[float, float]:
        return (self.x + self.width / 2.0, self.y + self.height / 2.0)

    def tiles(self) -> list[tuple[int, int]]:
        return [
            (tx, ty)
            for tx in range(self.x, self.x + self.width)
            for ty in range(self.y, self.y + self.height)
        ]

    def adjacent_tiles(self) -> set[tuple[int, int]]:
        adj: set[tuple[int, int]] = set()
        for tx in range(self.x, self.x + self.width):
            adj.add((tx, self.y - 1))
            adj.add((tx, self.y + self.height))
        for ty in range(self.y, self.y + self.height):
            adj.add((self.x - 1, ty))
            adj.add((self.x + self.width, ty))
        return adj


@dataclass
class PowerEntry:
    """An external electricity connection point at the edge of the layout."""

    x: int
    y: int
    road_type: str = "paved"  # 'paved' (71 tiles) or 'dirt' (48 tiles)
    max_range: int = 71
    lead_in_used: int = 0  # tiles already consumed before entering this block


@dataclass
class Layout:
    """Complete 2D CAD layout containing buildings, roads, railways, and power entry."""

    name: str
    buildings: list[PlacedBuilding] = field(default_factory=list)
    roads: set[tuple[int, int]] = field(default_factory=set)
    railways: set[tuple[int, int]] = field(default_factory=set)
    power_entries: list[PowerEntry] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)

    def bounding_box(self) -> tuple[int, int, int, int]:
        xs: list[int] = []
        ys: list[int] = []
        for b in self.buildings:
            xs.extend([b.x, b.x + b.width - 1])
            ys.extend([b.y, b.y + b.height - 1])
        for rx, ry in self.roads | self.railways:
            xs.append(rx)
            ys.append(ry)
        if not xs:
            return (0, 0, 0, 0)
        return (min(xs), min(ys), max(xs), max(ys))


@dataclass
class ValidationIssue:
    severity: str  # 'error' or 'warning'
    code: str
    message: str
    details: dict[str, Any] = field(default_factory=dict)


@dataclass
class ValidationReport:
    valid: bool
    issues: list[ValidationIssue] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    road_power_distances: dict[tuple[int, int], int] = field(default_factory=dict)
    building_power_distances: dict[str, int | None] = field(default_factory=dict)
    production_summary: dict[str, Any] = field(default_factory=dict)
