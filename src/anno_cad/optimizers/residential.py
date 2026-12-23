"""Exact CP-SAT Optimizer for Anno 1800 Residential Blocks.

Maximizes 3x3 residences subject to:
1. 100% inside Town Hall (4x4, R=20.0) circular radius (center-to-center).
2. 100% inside Post Office (4x6 or 6x4, R=24.0) or Post Box (1x1, R=12.0) circular radius.
3. Non-overlapping buildings and roads on the integer grid.
4. Every building adjacent to at least one road tile.
5. Single-side power grid entry on the West edge, with 100% connected road tree and
   every road/residence within `max_power_distance` paved road tiles (<= 71).
"""

from __future__ import annotations

import math
from typing import Any

from ortools.sat.python import cp_model

from ..models import Layout, PlacedBuilding, PowerEntry


def _dist(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])


def optimize_residential_block(
    *,
    post_type: str = "post_office",  # 'post_office' (4x6, R=24) or 'post_box' (1x1, R=12)
    post_offset: tuple[int, int] | None = None,
    post_rotated: bool = True,  # True -> 4x6 (w=4,h=6), False -> 6x4 (w=6,h=4)
    max_power_distance: int = 58,
    time_limit_seconds: float = 30.0,
    num_workers: int = 8,
    road_penalty: float = 0.002,
    name: str | None = None,
) -> tuple[Layout, dict[str, Any]]:
    """Solve for the maximum-residence layout using Google OR-Tools CP-SAT."""

    # 1. Fixed Town Hall (4x4, R=20.0) at (0, 0), center = (2.0, 2.0)
    th = PlacedBuilding(
        id="TH_1",
        kind="town_hall",
        x=0,
        y=0,
        width=4,
        height=4,
        guid=100415,
        identifier="Town hall",
        label="Town Hall",
        influence_radius=20.0,
        requires_road=True,
    )

    # 2. Fixed Post Office (4x6 or 6x4, R=24.0) or Post Box (1x1, R=12.0)
    if post_type == "post_office":
        pw, ph = (4, 6) if post_rotated else (6, 4)
        px, py = post_offset if post_offset is not None else ((4, -1) if post_rotated else (-1, 4))
        post = PlacedBuilding(
            id="PO_1",
            kind="post_office",
            x=px,
            y=py,
            width=pw,
            height=ph,
            guid=3741,
            identifier="Post office",
            label="Post Office",
            influence_radius=24.0,
            requires_road=True,
        )
    elif post_type == "post_box":
        px, py = post_offset if post_offset is not None else (4, 1)
        post = PlacedBuilding(
            id="PB_1",
            kind="post_box",
            x=px,
            y=py,
            width=1,
            height=1,
            guid=538,
            identifier="Post box",
            label="Post Box",
            influence_radius=12.0,
            requires_road=True,
        )
    else:
        raise ValueError(f"Unsupported post_type: {post_type}")

    fixed_buildings = [th, post]
    fixed_tiles: set[tuple[int, int]] = set()
    for fb in fixed_buildings:
        fixed_tiles.update(fb.tiles())

    # 3. Enumerate all valid 3x3 residence top-left positions (x, y)
    # Residence center is (x + 1.5, y + 1.5)
    search_r = int(math.ceil(min(th.influence_radius, post.influence_radius))) + 2
    cx_min = int(math.floor(min(th.center[0], post.center[0]) - search_r))
    cx_max = int(math.ceil(max(th.center[0], post.center[0]) + search_r))
    cy_min = int(math.floor(min(th.center[1], post.center[1]) - search_r))
    cy_max = int(math.ceil(max(th.center[1], post.center[1]) + search_r))

    candidates: list[tuple[int, int]] = []
    for x in range(cx_min, cx_max + 1):
        for y in range(cy_min, cy_max + 1):
            rc = (x + 1.5, y + 1.5)
            if _dist(rc, th.center) > th.influence_radius + 1e-9:
                continue
            if _dist(rc, post.center) > post.influence_radius + 1e-9:
                continue
            tiles = {(x + dx, y + dy) for dx in range(3) for dy in range(3)}
            if tiles & fixed_tiles:
                continue
            candidates.append((x, y))

    # 4. Determine allowed road grid tiles (all tiles covered by any candidate + 1-tile border)
    grid_tiles: set[tuple[int, int]] = set(fixed_tiles)
    for x, y in candidates:
        for dx in range(-1, 4):
            for dy in range(-1, 4):
                grid_tiles.add((x + dx, y + dy))
    # Road cannot be placed on fixed building tiles
    road_tiles_domain = sorted(grid_tiles - fixed_tiles)
    road_set = set(road_tiles_domain)

    # Single-side power entry on the West edge (minimum x at y close to Town Hall center y=2)
    west_x = min(tx for tx, _ in road_tiles_domain)
    west_candidates = sorted(
        [(tx, ty) for tx, ty in road_tiles_domain if tx == west_x],
        key=lambda t: abs(t[1] - 2),
    )
    power_entry_tile = west_candidates[0]

    # 5. Build CP-SAT model
    model = cp_model.CpModel()

    # Binary vars for candidate residences
    b_vars: dict[tuple[int, int], cp_model.IntVar] = {
        pos: model.NewBoolVar(f"res_{pos[0]}_{pos[1]}") for pos in candidates
    }

    # Binary vars for road tiles
    r_vars: dict[tuple[int, int], cp_model.IntVar] = {
        t: model.NewBoolVar(f"road_{t[0]}_{t[1]}") for t in road_tiles_domain
    }

    # Integer distance vars from single-side power entry (0..max_power_distance)
    d_vars: dict[tuple[int, int], cp_model.IntVar] = {
        t: model.NewIntVar(0, max_power_distance, f"dist_{t[0]}_{t[1]}")
        for t in road_tiles_domain
    }

    # Force power entry tile to be road with distance 0
    model.Add(r_vars[power_entry_tile] == 1)
    model.Add(d_vars[power_entry_tile] == 0)

    # Map each grid tile to candidate residences covering it
    tile_to_cands: dict[tuple[int, int], list[cp_model.IntVar]] = {t: [] for t in road_tiles_domain}
    for x, y in candidates:
        bv = b_vars[(x, y)]
        for dx in range(3):
            for dy in range(3):
                tile_to_cands[(x + dx, y + dy)].append(bv)

    # Constraint 1: No tile overlap between residences and roads
    for t in road_tiles_domain:
        covering = tile_to_cands[t]
        if covering:
            model.Add(r_vars[t] + sum(covering) <= 1)

    # Constraint 2: Every placed residence must touch at least one road tile
    for x, y in candidates:
        adj = []
        for dx in range(3):
            for ny in (y - 1, y + 3):
                if (x + dx, ny) in road_set:
                    adj.append(r_vars[(x + dx, ny)])
        for dy in range(3):
            for nx in (x - 1, x + 3):
                if (nx, y + dy) in road_set:
                    adj.append(r_vars[(nx, y + dy)])
        model.Add(sum(adj) >= b_vars[(x, y)])

    # Constraint 3: Fixed buildings (Town Hall & Post Office/Box) must touch at least one road tile
    for fb in fixed_buildings:
        adj = [r_vars[t] for t in fb.adjacent_tiles() if t in road_set]
        if adj:
            model.Add(sum(adj) >= 1)

    # Constraint 4: Spanning-tree parent & bounded road distance from single-side power entry
    # Every active road tile (except power_entry_tile) must pick 1 active neighbor with strictly smaller distance.
    for t in road_tiles_domain:
        if t == power_entry_tile:
            continue
        tx, ty = t
        neighbors = [
            (nx, ny)
            for nx, ny in ((tx + 1, ty), (tx - 1, ty), (tx, ty + 1), (tx, ty - 1))
            if (nx, ny) in road_set
        ]
        parent_vars = []
        for nb in neighbors:
            pv = model.NewBoolVar(f"p_{tx}_{ty}_{nb[0]}_{nb[1]}")
            parent_vars.append(pv)
            # If nb is parent of t: nb must be a road and d[t] >= d[nb] + 1
            model.Add(pv <= r_vars[nb])
            model.Add(d_vars[t] >= d_vars[nb] + 1).OnlyEnforceIf(pv)
        # Exactly one parent iff t is a road
        model.Add(sum(parent_vars) == r_vars[t])
        # Non-road tiles get distance 0 to reduce symmetry
        model.Add(d_vars[t] == 0).OnlyEnforceIf(r_vars[t].Not())

    # Objective: Maximize residences (weight 10000), softly minimize road tiles (weight ~20)
    # so we get clean, minimal-road layouts without sacrificing even a single house!
    road_w = max(1, int(round(10000 * road_penalty)))
    model.Maximize(
        10000 * sum(b_vars.values()) - road_w * sum(r_vars.values())
    )

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.num_search_workers = num_workers
    status = solver.Solve(model)

    status_name = solver.StatusName(status)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"CP-SAT failed to find a feasible layout: {status_name}")

    placed_buildings: list[PlacedBuilding] = list(fixed_buildings)
    res_idx = 1
    for pos in candidates:
        if solver.Value(b_vars[pos]) == 1:
            placed_buildings.append(
                PlacedBuilding(
                    id=f"R_{res_idx:03d}",
                    kind="residence",
                    x=pos[0],
                    y=pos[1],
                    width=3,
                    height=3,
                    guid=1010347,
                    identifier="Residence_tier05",
                    label=f"R{res_idx}",
                    requires_road=True,
                )
            )
            res_idx += 1

    active_roads = {t for t in road_tiles_domain if solver.Value(r_vars[t]) == 1}

    layout_name = name or f"Optimal Residential ({post_type}, TH R=20 + Post + Single-Side Power)"
    layout = Layout(
        name=layout_name,
        buildings=placed_buildings,
        roads=active_roads,
        power_entries=[
            PowerEntry(
                x=power_entry_tile[0],
                y=power_entry_tile[1],
                road_type="paved",
                max_range=71,
                lead_in_used=0,
            )
        ],
        metadata={
            "solver_status": status_name,
            "residences": res_idx - 1,
            "best_objective_bound": solver.BestObjectiveBound() / 10000.0,
            "solve_time_sec": round(solver.WallTime(), 2),
            "post_type": post_type,
            "max_power_distance_constraint": max_power_distance,
        },
    )

    stats = {
        "status": status_name,
        "residences": res_idx - 1,
        "road_tiles": len(active_roads),
        "upper_bound_residences": int(math.floor(solver.BestObjectiveBound() / 10000.0 + 1e-6)),
        "wall_time_sec": round(solver.WallTime(), 2),
    }
    return layout, stats
