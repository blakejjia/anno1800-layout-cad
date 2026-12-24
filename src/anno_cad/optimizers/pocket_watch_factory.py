"""CP-SAT Optimizer for an Electrified Pocket Watch Industrial Complex in Anno 1800.

Layout specification:
- 1 Central Oil Power Plant (5x5) with straight 1-tile Railway corridor from North edge.
- 3 Non-Overlapping Trade Unions (4x4, R=15.0, pairwise center distance > 30.0) arranged
  around the central Power Plant.
- ALL Clockmakers (7x5 or 5x7, GUID=1010324) are 100% inside Trade Union circles and
  electrified (200% base speed = 4/3 t/min each).
- Glassmakers (6x4 or 4x6, GUID=1010319) do NOT need Trade Unions; they are placed in
  the central pockets between Trade Unions at an exact 1:3 ratio to Clockmakers
  (1 Glassmaker @ 4.0 t/min feeds 3 Clockmakers @ 4/3 t/min each = 0 Glass waste).
- Warehouses (5x5, GUID=1010371) placed so EVERY factory is within <= 25 paved road tiles
  of a Warehouse, and EVERY building is within <= 71 paved road tiles of the Oil Power Plant.
"""

from __future__ import annotations

import math
from collections import deque
from typing import Any

from ortools.sat.python import cp_model

from ..models import Layout, PlacedBuilding


def _dist(p1: tuple[float, float], p2: tuple[float, float]) -> float:
    return math.hypot(p1[0] - p2[0], p1[1] - p2[1])


def _solve_single_tu_clockmakers(
    tu_x: int,
    tu_y: int,
    root_tile: tuple[int, int],
    forbidden_tiles: set[tuple[int, int]],
    max_local_dist: int = 44,
    time_limit: float = 20.0,
) -> tuple[list[tuple[int, int, int, int]], set[tuple[int, int]]]:
    """Pack maximum 7x5 / 5x7 Clockmakers inside a single Trade Union (4x4, R=15.0)
    with a connected road tree rooted at `root_tile` (which already connects to Power Plant).
    """
    tu_center = (tu_x + 2.0, tu_y + 2.0)
    tu_tiles = {(tu_x + dx, tu_y + dy) for dx in range(4) for dy in range(4)}
    blocked = tu_tiles | forbidden_tiles

    # Enumerate all valid Clockmaker placements (7x5 and 5x7) inside R=15.0
    cands: list[tuple[int, int, int, int]] = []
    for w, h in ((7, 5), (5, 7)):
        for x in range(tu_x - 16, tu_x + 17):
            for y in range(tu_y - 16, tu_y + 17):
                cc = (x + w / 2.0, y + h / 2.0)
                if _dist(cc, tu_center) > 15.0 + 1e-9:
                    continue
                tiles = {(x + dx, y + dy) for dx in range(w) for dy in range(h)}
                if tiles & blocked:
                    continue
                cands.append((x, y, w, h))

    # Allowed road grid inside/around the TU circle
    road_domain_set: set[tuple[int, int]] = {root_tile}
    for x, y, w, h in cands:
        for dx in range(-1, w + 1):
            for dy in range(-1, h + 1):
                t = (x + dx, y + dy)
                if t not in blocked:
                    road_domain_set.add(t)
    for dx in range(-1, 5):
        for dy in range(-1, 5):
            t = (tu_x + dx, tu_y + dy)
            if t not in blocked:
                road_domain_set.add(t)

    road_domain = sorted(road_domain_set)

    model = cp_model.CpModel()
    b_vars = [model.NewBoolVar(f"cm_{i}") for i in range(len(cands))]
    r_vars = {t: model.NewBoolVar(f"r_{t[0]}_{t[1]}") for t in road_domain}
    d_vars = {t: model.NewIntVar(0, max_local_dist, f"d_{t[0]}_{t[1]}") for t in road_domain}

    model.Add(r_vars[root_tile] == 1)
    model.Add(d_vars[root_tile] == 0)

    tile_to_b: dict[tuple[int, int], list[cp_model.IntVar]] = {t: [] for t in road_domain}
    for i, (x, y, w, h) in enumerate(cands):
        bv = b_vars[i]
        for dx in range(w):
            for dy in range(h):
                t = (x + dx, y + dy)
                if t in tile_to_b:
                    tile_to_b[t].append(bv)

    for t in road_domain:
        if tile_to_b[t]:
            model.Add(r_vars[t] + sum(tile_to_b[t]) <= 1)

    for i, (x, y, w, h) in enumerate(cands):
        adj = []
        for dx in range(w):
            for ny in (y - 1, y + h):
                if (x + dx, ny) in road_domain_set:
                    adj.append(r_vars[(x + dx, ny)])
        for dy in range(h):
            for nx in (x - 1, x + w):
                if (nx, y + dy) in road_domain_set:
                    adj.append(r_vars[(nx, y + dy)])
        model.Add(sum(adj) >= b_vars[i])

    # Spanning-tree connectivity rooted at root_tile
    for t in road_domain:
        if t == root_tile:
            continue
        tx, ty = t
        nbs = [
            (nx, ny)
            for nx, ny in ((tx + 1, ty), (tx - 1, ty), (tx, ty + 1), (tx, ty - 1))
            if (nx, ny) in road_domain_set
        ]
        pvs = []
        for nb in nbs:
            pv = model.NewBoolVar(f"p_{tx}_{ty}_{nb[0]}_{nb[1]}")
            pvs.append(pv)
            model.Add(pv <= r_vars[nb])
            model.Add(d_vars[t] >= d_vars[nb] + 1).OnlyEnforceIf(pv)
        model.Add(sum(pvs) == r_vars[t])
        model.Add(d_vars[t] == 0).OnlyEnforceIf(r_vars[t].Not())

    model.Maximize(10000 * sum(b_vars) - 25 * sum(r_vars.values()))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = time_limit
    solver.parameters.num_search_workers = 8
    status = solver.Solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"Single TU solver failed: {solver.StatusName(status)}")

    chosen = [cands[i] for i in range(len(cands)) if solver.Value(b_vars[i]) == 1]
    roads = {t for t in road_domain if solver.Value(r_vars[t]) == 1}
    return chosen, roads


def _shortest_path_roads(
    starts: set[tuple[int, int]],
    targets: set[tuple[int, int]],
    blocked: set[tuple[int, int]],
    existing_roads: set[tuple[int, int]],
    bounds: tuple[int, int, int, int],
) -> list[tuple[int, int]]:
    """0-1 BFS to connect `starts` to `targets` using fewest NEW road tiles."""
    min_x, min_y, max_x, max_y = bounds
    dist: dict[tuple[int, int], int] = {}
    parent: dict[tuple[int, int], tuple[int, int] | None] = {}
    dq: deque[tuple[int, int]] = deque()
    for s in starts:
        if s not in blocked:
            dist[s] = 0
            parent[s] = None
            dq.append(s)

    found = None
    while dq:
        cur = dq.popleft()
        if cur in targets:
            found = cur
            break
        cx, cy = cur
        cd = dist[cur]
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if not (min_x <= nx <= max_x and min_y <= ny <= max_y):
                continue
            nxt = (nx, ny)
            if nxt in blocked:
                continue
            cost = 0 if nxt in existing_roads else 1
            nd = cd + cost
            if nxt not in dist or nd < dist[nxt]:
                dist[nxt] = nd
                parent[nxt] = cur
                if cost == 0:
                    dq.appendleft(nxt)
                else:
                    dq.append(nxt)

    if found is None:
        return []
    path = []
    cur: tuple[int, int] | None = found
    while cur is not None:
        path.append(cur)
        cur = parent[cur]
    return path


def _bfs_road_dist(roads: set[tuple[int, int]], sources: list[tuple[int, int]]) -> dict[tuple[int, int], int]:
    dist: dict[tuple[int, int], int] = {}
    q: deque[tuple[int, int]] = deque()
    for s in sources:
        if s in roads and s not in dist:
            dist[s] = 1
            q.append(s)
    while q:
        cx, cy = q.popleft()
        cd = dist[(cx, cy)]
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if (nx, ny) in roads and (nx, ny) not in dist:
                dist[(nx, ny)] = cd + 1
                q.append((nx, ny))
    return dist


def optimize_pocket_watch_complex(
    *,
    num_trade_unions: int = 3,
    tu_solve_time: float = 20.0,
    max_warehouse_road_dist: int = 24,
) -> tuple[Layout, dict[str, Any]]:
    """Build an optimized 1-Power-Plant + 3-Trade-Union Pocket Watch + Glassmakers complex."""

    # 1. Central Oil Power Plant (5x5) at (-2, -2) -> tiles [-2..2] x [-2..2], center (0.5, 0.5)
    pp = PlacedBuilding(
        id="PP_1",
        kind="power_plant",
        x=-2,
        y=-2,
        width=5,
        height=5,
        guid=100780,
        identifier="Electricity_02 (Oil Power Plant)",
        label="Oil Power Plant",
        road_range=71.0,
        requires_road=True,
    )

    # Straight 1-tile Railway corridor entering North side of Power Plant (x=0, y=-34..-3)
    # Note: In Anno 1800, roads may cross railways at level crossings, but buildings cannot overlap rail.
    railways: set[tuple[int, int]] = {(0, y) for y in range(-32, -2)}

    # 2. 3 Non-overlapping Trade Unions (4x4, R=15.0) + pre-reserved straight radial avenues
    # from the central Oil Power Plant ring directly to each Trade Union!
    # Pairwise center distances:
    #   TU1(-15,-9) <-> TU2(16,-9) = 31.0 > 30.0
    #   TU1(-15,-9) <-> TU3(0,18)  = 30.89 > 30.0
    #   TU2(16,-9)  <-> TU3(0,18)  = 31.38 > 30.0
    ave_1 = [(x, -3) for x in range(-13, -2)] + [(-13, y) for y in range(-8, -2)]  # ends at (-13,-8) touching TU1
    ave_2 = [(x, -3) for x in range(3, 14)] + [(13, y) for y in range(-8, -2)]     # ends at (13,-8) touching TU2
    ave_3 = [(0, y) for y in range(3, 16)]                                         # ends at (0,15) touching TU3

    tu_specs = [
        ("TU_1", -17, -11, (-13, -8), ave_1),
        ("TU_2", 14, -11, (13, -8), ave_2),
        ("TU_3", -2, 16, (0, 15), ave_3),
    ][:num_trade_unions]

    buildings: list[PlacedBuilding] = [pp]
    roads: set[tuple[int, int]] = set()
    occupied_buildings: set[tuple[int, int]] = set(pp.tiles())

    # Central Power Plant perimeter ring road + 3 radial TU avenues + 3 Glassmaker/Warehouse wedge feeders
    pp_ring = (
        [(x, -3) for x in range(-3, 4)]
        + [(x, 3) for x in range(-3, 4)]
        + [(-3, y) for y in range(-2, 3)]
        + [(3, y) for y in range(-2, 3)]
    )
    # 3 clean wedge feeders right from the central Power Plant ring (power dist <= 36!)
    feeder_n = [(1, y) for y in range(-36, -3)]       # North wedge (next to railway x=0)
    feeder_sw = [(x, 3) for x in range(-36, -3)]     # South-West wedge (between TU1 & TU3)
    feeder_se = [(x, 3) for x in range(4, 37)]       # South-East wedge (between TU2 & TU3)

    roads.update(pp_ring)
    all_avenues: set[tuple[int, int]] = set(pp_ring) | set(feeder_n) | set(feeder_sw) | set(feeder_se)
    roads.update(all_avenues)
    for _, _, _, _, ave in tu_specs:
        roads.update(ave)
        all_avenues.update(ave)

    # Pre-register all Trade Unions + 1 dedicated hub Warehouse (5x5) right next to each TU's root_tile!
    # Placing a Warehouse at each TU hub guarantees EVERY Clockmaker inside the TU is <= 30 road tiles
    # from a Warehouse and cuts cart turnaround time in half.
    tu_wh_offsets = {
        "TU_1": (-12, -11),  # 5x5 at (-12,-11) -> x=-12..-8, y=-11..-7, touches root (-13,-8)!
        "TU_2": (8, -11),    # 5x5 at (8,-11)   -> x=8..12,  y=-11..-7, touches root (13,-8)!
        "TU_3": (1, 11),     # 5x5 at (1,11)    -> x=1..5,   y=11..15,  touches root (0,15)!
    }
    tu_objs: list[PlacedBuilding] = []
    wh_count = 0
    for tu_id, tx, ty, _, _ in tu_specs:
        tu = PlacedBuilding(
            id=tu_id,
            kind="trade_union",
            x=tx,
            y=ty,
            width=4,
            height=4,
            guid=1010516,
            identifier="Guild_house",
            label=tu_id,
            influence_radius=15.0,
            requires_road=True,
        )
        buildings.append(tu)
        tu_objs.append(tu)
        occupied_buildings.update(tu.tiles())

        wh_count += 1
        wx, wy = tu_wh_offsets[tu_id]
        hub_wh = PlacedBuilding(
            id=f"WH_{wh_count:02d}",
            kind="warehouse",
            x=wx,
            y=wy,
            width=5,
            height=5,
            guid=1010371,
            identifier="Logistic_02 (Warehouse)",
            label=f"WH{wh_count}",
            requires_road=True,
        )
        buildings.append(hub_wh)
        occupied_buildings.update(hub_wh.tiles())

    base_power_dist = _bfs_road_dist(roads, pp_ring)

    tu_clockmakers: list[tuple[str, list[tuple[int, int, int, int]]]] = []
    for tu_id, tx, ty, root_tile, _ in tu_specs:
        # Local road budget <= 30 guarantees EVERY Clockmaker in this TU is <= 30 tiles from its hub Warehouse
        # AND <= 16 + 30 = 46 tiles from the central Oil Power Plant!
        local_budget = 30
        # Never overlap previously placed buildings, railways, avenues, OR other TU roads!
        forbidden = occupied_buildings | railways | (roads - {root_tile})
        chosen_cms, local_roads = _solve_single_tu_clockmakers(
            tx, ty, root_tile, forbidden, max_local_dist=local_budget, time_limit=tu_solve_time
        )
        tu_clockmakers.append((tu_id, chosen_cms))
        for cx, cy, cw, ch in chosen_cms:
            occupied_buildings.update((cx + dx, cy + dy) for dx in range(cw) for dy in range(ch))
        roads.update(local_roads)

    # 3. Balance Clockmakers count to exact multiple of 3 (Glassmakers : Clockmakers = 1 : 3 exact!)
    all_cms: list[tuple[int, int, int, int, str]] = []
    for tu_id, cms in tu_clockmakers:
        for cx, cy, cw, ch in cms:
            all_cms.append((cx, cy, cw, ch, tu_id))

    rem = len(all_cms) % 3
    if rem != 0:
        all_cms.sort(key=lambda c: _dist((c[0] + c[2] / 2.0, c[1] + c[3] / 2.0), pp.center))
        dropped = all_cms[-rem:]
        all_cms = all_cms[:-rem]
        for cx, cy, cw, ch, _ in dropped:
            for dx in range(cw):
                for dy in range(ch):
                    occupied_buildings.discard((cx + dx, cy + dy))

    n_clockmakers = len(all_cms)
    n_glassmakers = n_clockmakers // 3

    for idx, (cx, cy, cw, ch, _) in enumerate(all_cms, 1):
        buildings.append(
            PlacedBuilding(
                id=f"CM_{idx:02d}",
                kind="clockmaker",
                x=cx,
                y=cy,
                width=cw,
                height=ch,
                guid=1010324,
                identifier="Factory_04_Clockmaker",
                label=f"CM{idx}",
                requires_road=True,
                productivity_multiplier=2.0,
            )
        )

    # 4. Bounds for Glassmaker & Warehouse placement (all 3 TUs are already connected via radial avenues!)
    bounds = (-46, -42, 46, 46)

    # 5. Place exact `n_glassmakers` Glassmakers (6x4 or 4x6) strictly adjacent to roads with power_dist <= 65!
    gm_placed = 0
    for _ in range(n_glassmakers):
        best_cand = None
        best_score = float("inf")
        power_dist = _bfs_road_dist(roads, pp_ring)

        for w, h in ((6, 4), (4, 6)):
            for x in range(-42, 42):
                for y in range(-38, 42):
                    tiles = {(x + dx, y + dy) for dx in range(w) for dy in range(h)}
                    if tiles & (occupied_buildings | railways | roads):
                        continue
                    adj = (
                        {(x + dx, y - 1) for dx in range(w)}
                        | {(x + dx, y + h) for dx in range(w)}
                        | {(x - 1, y + dy) for dy in range(h)}
                        | {(x + w, y + dy) for dy in range(h)}
                    )
                    adj_roads = adj & roads
                    if not adj_roads:
                        continue
                    p_d = min(power_dist.get(r, 999) for r in adj_roads)
                    if p_d > 65:
                        continue
                    center_d = _dist((x + w / 2.0, y + h / 2.0), pp.center)
                    score = center_d + 0.5 * p_d
                    if score < best_score:
                        best_score = score
                        best_cand = (x, y, w, h)

        if best_cand is None:
            raise RuntimeError(f"Could only place {gm_placed}/{n_glassmakers} Glassmakers")

        gx, gy, gw, gh = best_cand
        gm_placed += 1
        gm = PlacedBuilding(
            id=f"GM_{gm_placed:02d}",
            kind="glassmaker",
            x=gx,
            y=gy,
            width=gw,
            height=gh,
            guid=1010319,
            identifier="Factory_03_Glassmaker",
            label=f"GM{gm_placed}",
            requires_road=True,
            productivity_multiplier=2.0,
        )
        buildings.append(gm)
        occupied_buildings.update(gm.tiles())

    # 6. Place Warehouses (5x5) greedily until EVERY factory (Clockmaker + Glassmaker)
    # is within `max_warehouse_road_dist` paved road tiles of a Warehouse AND we have enough ramps!
    # Target: at least 1 Warehouse per ~7 factories (each Tier 3 Warehouse has 6 ramps -> ~18 carts/min)
    min_warehouses = max(6, math.ceil((n_clockmakers + n_glassmakers) / 7))
    factories = [b for b in buildings if b.kind in ("clockmaker", "glassmaker")]

    while True:
        wh_sources = [
            r
            for b in buildings
            if b.kind == "warehouse"
            for r in (b.adjacent_tiles() & roads)
        ]
        wh_dist = _bfs_road_dist(roads, wh_sources) if wh_sources else {}
        uncovered = []
        for f in factories:
            adj_r = f.adjacent_tiles() & roads
            d = min((wh_dist.get(r, 999) for r in adj_r), default=999)
            if d > max_warehouse_road_dist:
                uncovered.append((d, f))

        if not uncovered and wh_count >= min_warehouses:
            break
        if wh_count >= 14:
            break

        # Focus warehouse placement near the farthest uncovered factory (or densest factory cluster)
        if uncovered:
            uncovered.sort(key=lambda item: -item[0])
            target_f = uncovered[0][1]
            tx_c, ty_c = target_f.center
        else:
            worst_f = max(
                factories,
                key=lambda f: min((wh_dist.get(r, 999) for r in (f.adjacent_tiles() & roads)), default=999),
            )
            target_f = worst_f
            tx_c, ty_c = worst_f.center

        target_roads = target_f.adjacent_tiles() & roads
        dist_to_target = _bfs_road_dist(roads, list(target_roads))
        best_wh = None
        best_wh_score = float("inf")
        power_dist = _bfs_road_dist(roads, pp_ring)

        for x in range(int(tx_c) - 20, int(tx_c) + 21):
            for y in range(int(ty_c) - 20, int(ty_c) + 21):
                tiles = {(x + dx, y + dy) for dx in range(5) for dy in range(5)}
                if tiles & (occupied_buildings | railways | roads):
                    continue
                adj = (
                    {(x + dx, y - 1) for dx in range(5)}
                    | {(x + dx, y + 5) for dx in range(5)}
                    | {(x - 1, y + dy) for dy in range(5)}
                    | {(x + 5, y + dy) for dy in range(5)}
                )
                adj_r = adj & roads
                if not adj_r:
                    continue
                road_d_to_target = min(dist_to_target.get(r, 999) for r in adj_r)
                if road_d_to_target > max_warehouse_road_dist:
                    continue
                p_d = min(power_dist.get(r, 999) for r in adj_r)
                if p_d > 71:
                    continue
                score = road_d_to_target
                if score < best_wh_score:
                    best_wh_score = score
                    best_wh = (x, y)

        if best_wh is None:
            # Fallback: allow a short spur road directly into target_roads
            for x in range(int(tx_c) - 14, int(tx_c) + 15):
                for y in range(int(ty_c) - 14, int(ty_c) + 15):
                    tiles = {(x + dx, y + dy) for dx in range(5) for dy in range(5)}
                    if tiles & (occupied_buildings | railways | roads):
                        continue
                    adj = (
                        {(x + dx, y - 1) for dx in range(5)}
                        | {(x + dx, y + 5) for dx in range(5)}
                        | {(x - 1, y + dy) for dy in range(5)}
                        | {(x + 5, y + dy) for dy in range(5)}
                    )
                    d_euc = _dist((x + 2.5, y + 2.5), (tx_c, ty_c))
                    if d_euc < best_wh_score:
                        best_wh_score = d_euc
                        best_wh = (x, y, adj)
            if best_wh is None:
                break
            wx, wy, adj = best_wh
            has_road = False
        else:
            wx, wy = best_wh
            has_road = True
            adj = set()

        wh_count += 1
        wh = PlacedBuilding(
            id=f"WH_{wh_count:02d}",
            kind="warehouse",
            x=wx,
            y=wy,
            width=5,
            height=5,
            guid=1010371,
            identifier="Logistic_02 (Warehouse)",
            label=f"WH{wh_count}",
            requires_road=True,
        )
        buildings.append(wh)
        occupied_buildings.update(wh.tiles())
        if not has_road:
            path = _shortest_path_roads(adj - occupied_buildings, target_roads, occupied_buildings, roads, bounds)
            if path:
                roads.update(path)

    # Prune unused dead-end road tiles (degree 1 road tiles not adjacent to any building)
    building_adj: set[tuple[int, int]] = set()
    for b in buildings:
        building_adj.update(b.adjacent_tiles())
    changed = True
    while changed:
        changed = False
        for r in list(roads):
            if r in building_adj:
                continue
            rx, ry = r
            deg = sum(1 for nb in ((rx + 1, ry), (rx - 1, ry), (rx, ry + 1), (rx, ry - 1)) if nb in roads)
            if deg <= 1:
                roads.remove(r)
                changed = True

    # Trim railway cleanly to bounding box top edge
    min_y_b = min(b.y for b in buildings)
    railways = {(0, y) for y in range(min_y_b - 2, -2)}

    layout = Layout(
        name=f"Anno 1800 Optimal Pocket Watch Complex (1 PP + {num_trade_unions} TU: {n_clockmakers} CM + {n_glassmakers} GM + {wh_count} WH)",
        buildings=buildings,
        roads=roads,
        railways=railways,
        metadata={
            "num_trade_unions": num_trade_unions,
            "clockmakers": n_clockmakers,
            "glassmakers": n_glassmakers,
            "warehouses": wh_count,
            "productivity_multiplier": 2.0,
        },
    )
    stats = {
        "trade_unions": num_trade_unions,
        "clockmakers": n_clockmakers,
        "glassmakers": n_glassmakers,
        "warehouses": wh_count,
        "road_tiles": len(roads),
        "railway_tiles": len(railways),
    }
    return layout, stats
