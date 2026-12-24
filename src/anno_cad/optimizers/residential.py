"""Exact CP-SAT Optimizer for Anno 1800 Residential Blocks across all 4 regions.

Supports:
- Old World / Cape Trelawney: Town Hall (4x4, R=20) + Post Office (4x6, R=24) + Single-Side Power (<=71)
- New World:                  Town Hall (4x4, R=20) + Post Office (4x6, R=24) + Single-Side Power (<=71)
- Enbesa (Africa):            Town Hall (4x4, R=20), no Post Office, no Power (connected roads)
- The Arctic:                 Arctic Lodge (4x4, R=15) + Arctic Post Office (3x4, R=24, road<=25), no Power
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
    region: str = "old_world",
    admin_type: str = "town_hall",  # 'town_hall' (4x4, R=20) or 'arctic_lodge' (4x4, R=15)
    post_type: str | None = "post_office",  # 'post_office', 'arctic_post_office', 'post_box', or None
    post_offset: tuple[int, int] | None = None,
    post_rotated: bool = True,
    require_power: bool = True,
    max_power_distance: int = 58,
    max_road_distance_from_post: int | None = None,
    time_limit_seconds: float = 45.0,
    num_workers: int = 8,
    road_penalty: float = 0.002,
    residence_guid: int = 1010347,
    residence_identifier: str = "Residence_tier05",
    name: str | None = None,
) -> tuple[Layout, dict[str, Any]]:
    """Solve for the maximum-residence layout using Google OR-Tools CP-SAT."""

    # 1. Fixed admin hub (Town Hall 4x4 R=20, or Arctic Lodge 4x4 R=15) at (0, 0), center = (2, 2)
    if admin_type == "town_hall":
        admin = PlacedBuilding(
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
    elif admin_type == "arctic_lodge":
        admin = PlacedBuilding(
            id="AL_1",
            kind="arctic_lodge",
            x=0,
            y=0,
            width=4,
            height=4,
            guid=114746,
            identifier="Arctic_Lodge",
            label="Arctic Lodge",
            influence_radius=15.0,
            requires_road=True,
        )
    else:
        raise ValueError(f"Unsupported admin_type: {admin_type}")

    fixed_buildings: list[PlacedBuilding] = [admin]

    # 2. Optional fixed Post Office / Arctic Post Office / Post Box
    post: PlacedBuilding | None = None
    if post_type == "post_office":
        pw, ph = (4, 6) if post_rotated else (6, 4)
        px, py = post_offset if post_offset is not None else ((4, -1) if post_rotated else (-1, 4))
        po_guid = 3761 if region == "new_world" else 3741
        po_id = "Post office standalone Colony01" if region == "new_world" else "Post office"
        post = PlacedBuilding(
            id="PO_1",
            kind="post_office",
            x=px,
            y=py,
            width=pw,
            height=ph,
            guid=po_guid,
            identifier=po_id,
            label="Post Office",
            influence_radius=24.0,
            requires_road=True,
        )
    elif post_type == "arctic_post_office":
        pw, ph = (3, 4) if post_rotated else (4, 3)
        px, py = post_offset if post_offset is not None else ((4, 0) if post_rotated else (0, 4))
        post = PlacedBuilding(
            id="APO_1",
            kind="arctic_post_office",
            x=px,
            y=py,
            width=pw,
            height=ph,
            guid=4260,
            identifier="Service_arctic_02 (Post Office)",
            label="Arctic Post Office",
            influence_radius=24.0,
            road_range=25.0,
            requires_road=True,
        )
    elif post_type == "post_box":
        px, py = post_offset if post_offset is not None else (4, 1)
        pb_guid = 3661 if region == "new_world" else 538
        post = PlacedBuilding(
            id="PB_1",
            kind="post_box",
            x=px,
            y=py,
            width=1,
            height=1,
            guid=pb_guid,
            identifier="Post box",
            label="Post Box",
            influence_radius=12.0,
            requires_road=True,
        )
    elif post_type is not None:
        raise ValueError(f"Unsupported post_type: {post_type}")

    if post is not None:
        fixed_buildings.append(post)

    fixed_tiles: set[tuple[int, int]] = set()
    for fb in fixed_buildings:
        fixed_tiles.update(fb.tiles())

    # 3. Enumerate all valid 3x3 residence top-left positions (x, y)
    r_bound = admin.influence_radius
    if post is not None:
        r_bound = min(r_bound, post.influence_radius)
    search_r = int(math.ceil(r_bound)) + 3

    cx_min = int(math.floor(admin.center[0] - search_r))
    cx_max = int(math.ceil(admin.center[0] + search_r))
    cy_min = int(math.floor(admin.center[1] - search_r))
    cy_max = int(math.ceil(admin.center[1] + search_r))

    candidates: list[tuple[int, int]] = []
    for x in range(cx_min, cx_max + 1):
        for y in range(cy_min, cy_max + 1):
            rc = (x + 1.5, y + 1.5)
            if _dist(rc, admin.center) > admin.influence_radius + 1e-9:
                continue
            if post is not None and _dist(rc, post.center) > post.influence_radius + 1e-9:
                continue
            tiles = {(x + dx, y + dy) for dx in range(3) for dy in range(3)}
            if tiles & fixed_tiles:
                continue
            candidates.append((x, y))

    # 4. Allowed road grid tiles
    grid_tiles: set[tuple[int, int]] = set(fixed_tiles)
    for x, y in candidates:
        for dx in range(-1, 4):
            for dy in range(-1, 4):
                grid_tiles.add((x + dx, y + dy))
    road_tiles_domain = sorted(grid_tiles - fixed_tiles)
    road_set = set(road_tiles_domain)

    # Choose spanning-tree root tile:
    # - If require_power: West edge entry tile (single-side power connection)
    # - Else if Arctic Post Office with road reach constraint: tile adjacent to Arctic Post Office
    # - Else: a tile adjacent to admin hub (guarantees 100% road connectivity!)
    if require_power:
        west_x = min(tx for tx, _ in road_tiles_domain)
        west_candidates = sorted(
            [(tx, ty) for tx, ty in road_tiles_domain if tx == west_x],
            key=lambda t: abs(t[1] - 2),
        )
        root_tile = west_candidates[0]
        max_tree_dist = max_power_distance
    elif post is not None and max_road_distance_from_post is not None:
        # Pick a road tile touching post (south/bottom center of post)
        post_adj = sorted(
            [t for t in post.adjacent_tiles() if t in road_set],
            key=lambda t: (abs(t[0] - post.center[0]) + abs(t[1] - (post.y + post.height))),
        )
        root_tile = post_adj[0]
        max_tree_dist = max_road_distance_from_post
    else:
        admin_adj = sorted(
            [t for t in admin.adjacent_tiles() if t in road_set],
            key=lambda t: (abs(t[0] - admin.center[0]) + abs(t[1] - (admin.y + admin.height))),
        )
        root_tile = admin_adj[0]
        max_tree_dist = 120

    # 5. Build CP-SAT model
    model = cp_model.CpModel()

    b_vars: dict[tuple[int, int], cp_model.IntVar] = {
        pos: model.NewBoolVar(f"res_{pos[0]}_{pos[1]}") for pos in candidates
    }
    r_vars: dict[tuple[int, int], cp_model.IntVar] = {
        t: model.NewBoolVar(f"road_{t[0]}_{t[1]}") for t in road_tiles_domain
    }
    d_vars: dict[tuple[int, int], cp_model.IntVar] = {
        t: model.NewIntVar(0, max_tree_dist, f"dist_{t[0]}_{t[1]}")
        for t in road_tiles_domain
    }

    model.Add(r_vars[root_tile] == 1)
    model.Add(d_vars[root_tile] == 0)

    tile_to_cands: dict[tuple[int, int], list[cp_model.IntVar]] = {t: [] for t in road_tiles_domain}
    for x, y in candidates:
        bv = b_vars[(x, y)]
        for dx in range(3):
            for dy in range(3):
                tile_to_cands[(x + dx, y + dy)].append(bv)

    # No overlap between residences and roads
    for t in road_tiles_domain:
        covering = tile_to_cands[t]
        if covering:
            model.Add(r_vars[t] + sum(covering) <= 1)

    # Every placed residence touches >= 1 road tile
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

    # Fixed buildings touch >= 1 road tile
    for fb in fixed_buildings:
        adj = [r_vars[t] for t in fb.adjacent_tiles() if t in road_set]
        if adj:
            model.Add(sum(adj) >= 1)

    # Spanning-tree road connectivity + bounded distance
    for t in road_tiles_domain:
        if t == root_tile:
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
            model.Add(pv <= r_vars[nb])
            model.Add(d_vars[t] >= d_vars[nb] + 1).OnlyEnforceIf(pv)
        model.Add(sum(parent_vars) == r_vars[t])
        model.Add(d_vars[t] == 0).OnlyEnforceIf(r_vars[t].Not())

    road_w = max(1, int(round(10000 * road_penalty)))
    model.Maximize(10000 * sum(b_vars.values()) - road_w * sum(r_vars.values()))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit_seconds
    solver.parameters.num_search_workers = num_workers
    status = solver.Solve(model)

    status_name = solver.StatusName(status)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"CP-SAT failed for region={region}: {status_name}")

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
                    guid=residence_guid,
                    identifier=residence_identifier,
                    label=f"R{res_idx}",
                    requires_road=True,
                )
            )
            res_idx += 1

    active_roads = {t for t in road_tiles_domain if solver.Value(r_vars[t]) == 1}
    power_entries = (
        [PowerEntry(x=root_tile[0], y=root_tile[1], road_type="paved", max_range=71, lead_in_used=0)]
        if require_power
        else []
    )

    layout = Layout(
        name=name or f"Optimal Residential ({region})",
        buildings=placed_buildings,
        roads=active_roads,
        power_entries=power_entries,
        metadata={
            "region": region,
            "solver_status": status_name,
            "residences": res_idx - 1,
            "best_objective_bound": solver.BestObjectiveBound() / 10000.0,
            "solve_time_sec": round(solver.WallTime(), 2),
            "admin_type": admin_type,
            "post_type": post_type,
            "require_power": require_power,
        },
    )

    stats = {
        "region": region,
        "status": status_name,
        "residences": res_idx - 1,
        "road_tiles": len(active_roads),
        "upper_bound_residences": int(math.floor(solver.BestObjectiveBound() / 10000.0 + 1e-6)),
        "wall_time_sec": round(solver.WallTime(), 2),
    }
    return layout, stats
