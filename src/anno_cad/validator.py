"""CAD Design Checker & Production I/O Validator for Anno 1800 layouts."""

from __future__ import annotations

import math
from collections import defaultdict, deque
from typing import Any

from .database import AnnoDatabase
from .models import Layout, PlacedBuilding, ValidationIssue, ValidationReport


def _euclidean(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])


def is_in_circular_radius(
    source: PlacedBuilding,
    target: PlacedBuilding,
    mode: str = "center",
) -> tuple[bool, float]:
    """Check Anno 1800 circular influence coverage.

    In Anno 1800, Town Hall / Trade Union / Post Office / Post Box coverage is measured
    center-to-center <= radius.
    """
    r = source.influence_radius
    if r <= 0:
        return (False, float("inf"))
    sc = source.center
    if mode == "center":
        dist = _euclidean(sc, target.center)
        return (dist <= r + 1e-9, dist)
    if mode == "any_tile":
        best = min(_euclidean(sc, (tx + 0.5, ty + 0.5)) for tx, ty in target.tiles())
        return (best <= r + 1e-9, best)
    if mode == "all_tiles":
        worst = max(_euclidean(sc, (tx + 0.5, ty + 0.5)) for tx, ty in target.tiles())
        return (worst <= r + 1e-9, worst)
    raise ValueError(f"Unknown coverage mode: {mode}")


def compute_road_bfs(
    roads: set[tuple[int, int]],
    sources: list[tuple[int, int, int]],
) -> dict[tuple[int, int], int]:
    """Multi-source BFS over 4-connected road tiles.

    Each source is (x, y, initial_distance).
    """
    dist: dict[tuple[int, int], int] = {}
    q: deque[tuple[int, int]] = deque()
    for sx, sy, d0 in sources:
        if (sx, sy) in roads:
            if (sx, sy) not in dist or d0 < dist[(sx, sy)]:
                dist[(sx, sy)] = d0
                q.append((sx, sy))

    while q:
        cx, cy = q.popleft()
        cd = dist[(cx, cy)]
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if (nx, ny) in roads and (nx, ny) not in dist:
                dist[(nx, ny)] = cd + 1
                q.append((nx, ny))
    return dist


def compute_production_summary(
    layout: Layout,
    db: AnnoDatabase | None,
) -> dict[str, Any]:
    """Aggregate total inputs/min, outputs/min, workforce, and maintenance for factories."""
    if db is None:
        return {}

    inputs_tpm: dict[str, float] = defaultdict(float)
    outputs_tpm: dict[str, float] = defaultdict(float)
    maintenance: dict[str, float] = defaultdict(float)
    factory_counts: dict[str, int] = defaultdict(int)

    for b in layout.buildings:
        if b.guid is None:
            continue
        fac = db.get_factory_by_guid(b.guid)
        if not fac:
            continue
        mult = b.productivity_multiplier
        fname = f"{fac['name_zh']} ({fac['name_en']})"
        factory_counts[fname] += 1
        for inp in fac.get("inputs", []):
            key = f"{inp['product_zh']} ({inp['product_en']})"
            inputs_tpm[key] += inp["tons_per_min"] * mult
        for out in fac.get("outputs", []):
            key = f"{out['product_zh']} ({out['product_en']})"
            outputs_tpm[key] += out["tons_per_min"] * mult
        for m in fac.get("maintenances", []):
            key = f"{m['name_zh']} ({m['name_en']})"
            maintenance[key] += m["amount"]

    net_tpm: dict[str, float] = {}
    all_goods = sorted(set(inputs_tpm.keys()) | set(outputs_tpm.keys()))
    for g in all_goods:
        net_tpm[g] = round(outputs_tpm[g] - inputs_tpm[g], 4)

    return {
        "factory_counts": dict(factory_counts),
        "inputs_per_min": {k: round(v, 4) for k, v in sorted(inputs_tpm.items())},
        "outputs_per_min": {k: round(v, 4) for k, v in sorted(outputs_tpm.items())},
        "net_per_min": net_tpm,
        "maintenance_and_workforce": {k: round(v, 2) for k, v in sorted(maintenance.items())},
    }


def validate_layout(
    layout: Layout,
    db: AnnoDatabase | None = None,
    *,
    required_radius_kinds: list[str] | None = None,
    required_radius_targets: dict[str, list[str]] | None = None,
    require_power_for_kinds: list[str] | None = None,
    require_warehouse_for_kinds: list[str] | None = None,
    check_non_overlapping_radius_kinds: list[str] | None = None,
    coverage_mode: str = "center",
    max_power_road_distance: int = 71,
    max_warehouse_road_distance: int = 28,
) -> ValidationReport:
    """Run all hard-constraint checks on a layout and return a detailed report."""
    issues: list[ValidationIssue] = []

    # 1. Tile occupancy & overlap check
    occupied: dict[tuple[int, int], str] = {}
    for b in layout.buildings:
        for tile in b.tiles():
            if tile in occupied:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="BUILDING_OVERLAP",
                        message=f"Building {b.id} overlaps {occupied[tile]} at {tile}",
                        details={"tile": tile, "a": occupied[tile], "b": b.id},
                    )
                )
            occupied[tile] = b.id
            if tile in layout.roads:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="ROAD_BUILDING_OVERLAP",
                        message=f"Building {b.id} overlaps road at {tile}",
                        details={"tile": tile, "building": b.id},
                    )
                )

    # 2. Road adjacency check
    for b in layout.buildings:
        if not b.requires_road:
            continue
        adj_roads = b.adjacent_tiles() & layout.roads
        if not adj_roads:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="NO_ROAD_ACCESS",
                    message=f"Building {b.id} ({b.kind}) has no adjacent road tile",
                    details={"building": b.id, "pos": (b.x, b.y)},
                )
            )

    # 3. Road connectivity check (all roads connected in 1 component)
    if layout.roads:
        start_road = next(iter(layout.roads))
        comp = compute_road_bfs(layout.roads, [(start_road[0], start_road[1], 0)])
        if len(comp) < len(layout.roads):
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="DISCONNECTED_ROADS",
                    message=f"Road network is disconnected: {len(comp)}/{len(layout.roads)} tiles reachable",
                )
            )

    # 4. Power network BFS check
    power_sources: list[tuple[int, int, int]] = []
    for pe in layout.power_entries:
        if (pe.x, pe.y) not in layout.roads:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="POWER_ENTRY_NOT_ON_ROAD",
                    message=f"Power entry ({pe.x}, {pe.y}) is not on a road tile",
                )
            )
        else:
            power_sources.append((pe.x, pe.y, pe.lead_in_used))

    for b in layout.buildings:
        if b.kind == "power_plant":
            for rt in b.adjacent_tiles() & layout.roads:
                power_sources.append((rt[0], rt[1], 1))

    road_power_dist = compute_road_bfs(layout.roads, power_sources) if power_sources else {}
    building_power_dist: dict[str, int | None] = {}
    max_b_power = 0
    for b in layout.buildings:
        adj_roads = b.adjacent_tiles() & layout.roads
        reachable = [road_power_dist[r] for r in adj_roads if r in road_power_dist]
        if reachable:
            d = min(reachable)
            building_power_dist[b.id] = d
            if d > max_b_power:
                max_b_power = d
        else:
            building_power_dist[b.id] = None

    if require_power_for_kinds:
        for b in layout.buildings:
            if b.kind in require_power_for_kinds:
                d = building_power_dist.get(b.id)
                if d is None or d > max_power_road_distance:
                    issues.append(
                        ValidationIssue(
                            severity="error",
                            code="POWER_OUT_OF_RANGE",
                            message=(
                                f"Building {b.id} power road distance is {d} "
                                f"(max allowed: {max_power_road_distance})"
                            ),
                            details={"building": b.id, "distance": d},
                        )
                    )

    # 5. Circular radius coverage checks (e.g. town_hall, post_office, trade_union)
    by_kind: dict[str, list[PlacedBuilding]] = defaultdict(list)
    for b in layout.buildings:
        by_kind[b.kind].append(b)

    coverage_stats: dict[str, Any] = {}
    radius_checks: dict[str, list[str]] = {}
    if required_radius_kinds:
        for rk in required_radius_kinds:
            radius_checks[rk] = ["residence"]
    if required_radius_targets:
        for rk, tks in required_radius_targets.items():
            radius_checks[rk] = tks

    for rkind, target_kinds in radius_checks.items():
        sources = by_kind.get(rkind, [])
        targets = [b for tk in target_kinds for b in by_kind.get(tk, [])]
        if not sources:
            issues.append(
                ValidationIssue(
                    severity="error",
                    code="MISSING_RANGE_BUILDING",
                    message=f"Required range building kind '{rkind}' is missing",
                )
            )
            continue
        covered_count = 0
        max_dist = 0.0
        for tgt in targets:
            best_ok = False
            best_d = float("inf")
            for src in sources:
                ok, d = is_in_circular_radius(src, tgt, mode=coverage_mode)
                if d < best_d:
                    best_d = d
                if ok:
                    best_ok = True
            if best_ok:
                covered_count += 1
                max_dist = max(max_dist, best_d)
            else:
                issues.append(
                    ValidationIssue(
                        severity="error",
                        code="OUT_OF_RADIUS",
                        message=(
                            f"Building {tgt.id} ({tgt.kind}) at ({tgt.x},{tgt.y}) outside "
                            f"{rkind} radius (dist={best_d:.2f})"
                        ),
                        details={"building": tgt.id, "source_kind": rkind, "dist": best_d},
                    )
                )
        coverage_stats[rkind] = {
            "covered": covered_count,
            "total": len(targets),
            "max_center_distance": round(max_dist, 3),
        }

    # 5b. Non-overlapping radius check (e.g. Trade Union / Town Hall circles cannot overlap)
    if check_non_overlapping_radius_kinds:
        for rkind in check_non_overlapping_radius_kinds:
            srcs = by_kind.get(rkind, [])
            for i in range(len(srcs)):
                for j in range(i + 1, len(srcs)):
                    d = _euclidean(srcs[i].center, srcs[j].center)
                    min_req = srcs[i].influence_radius + srcs[j].influence_radius
                    if d < min_req - 1e-6:
                        issues.append(
                            ValidationIssue(
                                severity="error",
                                code="RADIUS_OVERLAP",
                                message=(
                                    f"{srcs[i].id} and {srcs[j].id} radii overlap "
                                    f"(dist={d:.2f} < {min_req:.2f})"
                                ),
                                details={"a": srcs[i].id, "b": srcs[j].id, "dist": d, "min_req": min_req},
                            )
                        )

    # 5c. Warehouse road-distance check
    max_wh_dist = None
    if require_warehouse_for_kinds:
        wh_sources: list[tuple[int, int, int]] = []
        for wh in by_kind.get("warehouse", []):
            for rt in wh.adjacent_tiles() & layout.roads:
                wh_sources.append((rt[0], rt[1], 1))
        wh_road_dist = compute_road_bfs(layout.roads, wh_sources) if wh_sources else {}
        max_wh_dist = 0
        for tk in require_warehouse_for_kinds:
            for b in by_kind.get(tk, []):
                adj = b.adjacent_tiles() & layout.roads
                dists = [wh_road_dist[r] for r in adj if r in wh_road_dist]
                if not dists or min(dists) > max_warehouse_road_distance:
                    d_val = min(dists) if dists else None
                    issues.append(
                        ValidationIssue(
                            severity="error",
                            code="WAREHOUSE_OUT_OF_RANGE",
                            message=(
                                f"Factory {b.id} warehouse road dist is {d_val} "
                                f"(max allowed: {max_warehouse_road_distance})"
                            ),
                            details={"building": b.id, "distance": d_val},
                        )
                    )
                else:
                    max_wh_dist = max(max_wh_dist, min(dists))

    # 6. Bounding box & efficiency metrics
    min_x, min_y, max_x, max_y = layout.bounding_box()
    bbox_w = (max_x - min_x + 1) if layout.buildings or layout.roads else 0
    bbox_h = (max_y - min_y + 1) if layout.buildings or layout.roads else 0
    bbox_area = bbox_w * bbox_h
    building_tiles = sum(b.width * b.height for b in layout.buildings)
    residence_tiles = sum(b.width * b.height for b in by_kind.get("residence", []))
    road_tiles = len(layout.roads)
    used_tiles = building_tiles + road_tiles

    metrics = {
        "building_count": len(layout.buildings),
        "counts_by_kind": {k: len(v) for k, v in sorted(by_kind.items())},
        "road_tiles": road_tiles,
        "building_tiles": building_tiles,
        "residence_tiles": residence_tiles,
        "used_tiles": used_tiles,
        "bounding_box": {"width": bbox_w, "height": bbox_h, "area": bbox_area},
        "space_efficiency_used_over_bbox": round(used_tiles / bbox_area, 4) if bbox_area else 0.0,
        "residence_tile_ratio_over_used": round(residence_tiles / used_tiles, 4) if used_tiles else 0.0,
        "max_building_power_road_distance": max_b_power if power_sources else None,
        "max_road_power_distance": max(road_power_dist.values()) if road_power_dist else None,
        "max_factory_warehouse_road_distance": max_wh_dist,
        "coverage": coverage_stats,
    }

    prod_summary = compute_production_summary(layout, db)
    valid = not any(i.severity == "error" for i in issues)

    return ValidationReport(
        valid=valid,
        issues=issues,
        metrics=metrics,
        road_power_distances=road_power_dist,
        building_power_distances=building_power_dist,
        production_summary=prod_summary,
    )
