"""Anno Designer / Wiki City Layouts style HD 2D CAD Blueprint PNG renderer."""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.offsetbox import AnnotationBbox, OffsetImage
from PIL import Image

from .models import Layout, ValidationReport

DEFAULT_ICONS_DIR = Path(__file__).resolve().parents[2] / "data" / "icons"
DEFAULT_BUILDINGS_JSON = Path(__file__).resolve().parents[2] / "data" / "processed" / "buildings.json"
_GUID_ICON_MAP: dict[int, str] | None = None


def _get_guid_icon_map() -> dict[int, str]:
    global _GUID_ICON_MAP
    if _GUID_ICON_MAP is None:
        _GUID_ICON_MAP = {}
        if DEFAULT_BUILDINGS_JSON.exists():
            import json
            for b in json.loads(DEFAULT_BUILDINGS_JSON.read_text(encoding="utf-8")):
                if b.get("guid") is not None and b.get("icon_file"):
                    _GUID_ICON_MAP[int(b["guid"])] = b["icon_file"]
    return _GUID_ICON_MAP

# Classic Anno Designer flat palette (fill, border)
KIND_COLORS: dict[str, tuple[str, str]] = {
    "residence": ("#5B7FA6", "#1A1A1A"),
    "town_hall": ("#FF5C93", "#1A1A1A"),
    "arctic_lodge": ("#FF7F50", "#1A1A1A"),
    "post_office": ("#7ED38E", "#1A1A1A"),
    "arctic_post_office": ("#7ED38E", "#1A1A1A"),
    "post_box": ("#52BE80", "#1A1A1A"),
    "trade_union": ("#BA68C8", "#1A1A1A"),
    "power_plant": ("#FFF200", "#1A1A1A"),
    "clockmaker": ("#5C9CE6", "#1A1A1A"),
    "glassmaker": ("#80CBC4", "#1A1A1A"),
    "factory": ("#F5B041", "#1A1A1A"),
    "warehouse": ("#FFDAB9", "#1A1A1A"),
    "public": ("#FFD8B1", "#1A1A1A"),
}

KIND_DEFAULT_ICONS: dict[str, str] = {
    "residence": "A7_resident.png",
    "town_hall": "A7_townhall.png",
    "arctic_lodge": "A7_townhall.png",
    "post_office": "A7_post_office_dlc11.png",
    "arctic_post_office": "A7_post_office.png",
    "post_box": "A7_postbox_b.png",
    "trade_union": "A7_guildhouse.png",
    "power_plant": "A7_electric_works_oil.png",
    "clockmaker": "A7_pocket_watch.png",
    "glassmaker": "A7_glass.png",
    "warehouse": "A7_warehouse.png",
}

RADIUS_COLORS: dict[str, str] = {
    "town_hall": "#D81B60",
    "arctic_lodge": "#D84315",
    "post_office": "#1E8449",
    "arctic_post_office": "#1E8449",
    "post_box": "#1E8449",
    "trade_union": "#7D3C98",
}

# Smooth electric yellow -> amber -> orange-red power gradient
POWER_CMAP = LinearSegmentedColormap.from_list(
    "anno_power",
    ["#FFF176", "#FFD54F", "#FFB300", "#FB8C00", "#E53935"],
)


def _load_icon(kind: str, icons_dir: Path, guid: int | None = None) -> Image.Image | None:
    fname = None
    if guid is not None:
        fname = _get_guid_icon_map().get(int(guid))
    if not fname:
        fname = KIND_DEFAULT_ICONS.get(kind)
    if not fname:
        return None
    p = icons_dir / fname
    if not p.exists():
        return None
    return Image.open(p).convert("RGBA")


def render_layout_png(
    layout: Layout,
    report: ValidationReport,
    out_path: Path | str,
    title: str | None = None,
    icons_dir: Path | str = DEFAULT_ICONS_DIR,
) -> Path:
    """Render a clean, light-mode Anno Designer style 2D CAD blueprint with power gradient."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    icons_path = Path(icons_dir)

    min_x, min_y, max_x, max_y = layout.bounding_box()
    pad = 2
    x0, x1 = min_x - pad, max_x + 1 + pad
    y0, y1 = min_y - pad, max_y + 1 + pad
    if layout.metadata.get("repeat_x"):
        for b in layout.buildings:
            cy = b.center[1]
            y0 = min(y0, int(cy - b.influence_radius) - pad)
            y1 = max(y1, int(cy + b.influence_radius) + pad)
    grid_w = x1 - x0
    grid_h = y1 - y0

    # Size figure proportionally to grid so tiles are always square and crisp
    fig_h = 10.5
    grid_fig_w = fig_h * (grid_w / max(grid_h, 1))
    panel_w = 2.6
    fig_w = grid_fig_w + panel_w

    fig = plt.figure(figsize=(fig_w, fig_h), dpi=180, facecolor="#FFFFFF")
    gs = fig.add_gridspec(1, 2, width_ratios=[grid_fig_w, panel_w], wspace=0.03)
    ax = fig.add_subplot(gs[0])
    ax_info = fig.add_subplot(gs[1])

    ax.set_facecolor("#FFFFFF")
    ax.set_aspect("equal")
    ax.set_xlim(x0, x1)
    ax.set_ylim(y1, y0)
    ax.set_xticks([])
    ax.set_yticks([])
    for spine in ax.spines.values():
        spine.set_edgecolor("#222222")
        spine.set_linewidth(0.8)

    # 1. Clean Anno Designer 1x1 gridlines on white background
    for gx in range(x0, x1 + 1):
        ax.axvline(gx, color="#000000", linewidth=0.35, alpha=0.35, zorder=1)
    for gy in range(y0, y1 + 1):
        ax.axhline(gy, color="#000000", linewidth=0.35, alpha=0.35, zorder=1)

    # 2. Seamless borderless roads colored by smooth power-distance gradient
    for rx, ry in layout.roads:
        d = report.road_power_distances.get((rx, ry))
        if d is not None:
            norm = min(1.0, max(0.0, d / 71.0))
            rcolor = POWER_CMAP(norm)
        else:
            rcolor = "#A6A6A6"
        # Slight overlap (+0.02) removes hairline seams between adjacent road tiles
        rect = patches.Rectangle(
            (rx - 0.01, ry - 0.01),
            1.02,
            1.02,
            facecolor=rcolor,
            edgecolor="none",
            zorder=2,
        )
        ax.add_patch(rect)

    # 2b. Draw railway tiles (dark steel track with cross-ties)
    for rx, ry in layout.railways:
        rect = patches.Rectangle(
            (rx, ry),
            1.0,
            1.0,
            facecolor="#546E7A",
            edgecolor="#263238",
            linewidth=0.4,
            hatch="xxx",
            alpha=0.9,
            zorder=3,
        )
        ax.add_patch(rect)

    # 3. Buildings with classic Anno Designer flat colors, crisp borders & official game icons
    icon_cache: dict[str, Image.Image | None] = {}
    # Estimate pixels per tile to scale icons cleanly inside each building
    px_per_tile = (fig_h * 72.0) / max(grid_h, 1)  # points per tile

    for b in layout.buildings:
        fc, ec = KIND_COLORS.get(b.kind, ("#D5D8DC", "#1A1A1A"))
        rect = patches.Rectangle(
            (b.x, b.y),
            b.width,
            b.height,
            facecolor=fc,
            edgecolor=ec,
            linewidth=0.9 if b.kind == "residence" else 1.3,
            zorder=4,
        )
        ax.add_patch(rect)

        cache_key = f"{b.kind}:{b.guid}"
        if cache_key not in icon_cache:
            icon_cache[cache_key] = _load_icon(b.kind, icons_path, guid=b.guid)
        img = icon_cache[cache_key]
        cx, cy = b.center
        if img is not None:
            min_dim = min(b.width, b.height)
            target_pt = min_dim * px_per_tile * (0.76 if b.kind == "residence" else 0.72)
            zoom = target_pt / max(img.size)
            ab = AnnotationBbox(
                OffsetImage(img, zoom=zoom),
                (cx, cy),
                frameon=False,
                zorder=5,
            )
            ax.add_artist(ab)
        elif b.kind != "residence":
            ax.text(
                cx,
                cy,
                b.label or b.kind,
                color="#111111",
                fontsize=7.5,
                fontweight="bold",
                ha="center",
                va="center",
                zorder=5,
            )

    # 4. Single-side power entry marker (electric icon)
    elec_img = _load_icon("power_plant", icons_path)
    for pe in layout.power_entries:
        if elec_img is not None:
            zoom = (1.55 * px_per_tile) / max(elec_img.size)
            ab = AnnotationBbox(
                OffsetImage(elec_img, zoom=zoom),
                (pe.x + 0.5, pe.y + 0.5),
                frameon=True,
                bboxprops=dict(boxstyle="round,pad=0.12", facecolor="#FFF200", edgecolor="#1A1A1A", lw=1.0),
                zorder=8,
            )
            ax.add_artist(ab)
        else:
            ax.plot(pe.x + 0.5, pe.y + 0.5, marker="P", markersize=11, color="#FFF200", markeredgecolor="#1A1A1A", zorder=8)

    # 5. Subtle dashed circular influence radii
    for b in layout.buildings:
        if b.influence_radius > 0:
            cx, cy = b.center
            rc = RADIUS_COLORS.get(b.kind, "#333333")
            circ = patches.Circle(
                (cx, cy),
                b.influence_radius,
                fill=False,
                edgecolor=rc,
                linewidth=1.5,
                linestyle="--",
                alpha=0.8,
                zorder=7,
            )
            ax.add_patch(circ)

    # 6. Minimal Anno Designer style right-hand summary cards
    ax_info.set_facecolor("#FFFFFF")
    ax_info.axis("off")

    m = report.metrics
    counts = m.get("counts_by_kind", {})
    bbox = m.get("bounding_box", {})
    max_pd = m.get("max_building_power_road_distance") or 0

    def draw_card(y_top: float, height: float, heading: str, body_lines: list[tuple[str, str, str]]) -> float:
        card = patches.FancyBboxPatch(
            (0.03, y_top - height),
            0.94,
            height,
            boxstyle="round,pad=0.012,rounding_size=0.015",
            facecolor="#FAFAFA",
            edgecolor="#D5D8DC",
            linewidth=0.9,
            transform=ax_info.transAxes,
        )
        ax_info.add_patch(card)
        ax_info.text(
            0.07,
            y_top - 0.015,
            heading,
            color="#566573",
            fontsize=8.5,
            fontweight="bold",
            va="top",
            ha="left",
            transform=ax_info.transAxes,
        )
        yy = y_top - 0.045
        for txt, col, wt in body_lines:
            ax_info.text(
                0.07,
                yy,
                txt,
                color=col,
                fontsize=8.2,
                fontweight=wt,
                va="top",
                ha="left",
                transform=ax_info.transAxes,
            )
            yy -= 0.026
        return y_top - height - 0.02

    y = 0.99
    status_txt = "PASS" if report.valid else f"FAIL ({len(report.issues)})"
    status_col = "#1E8449" if report.valid else "#C0392B"
    y = draw_card(
        y,
        0.08,
        "CAD Check",
        [(status_txt, status_col, "bold")],
    )

    y = draw_card(
        y,
        0.105,
        "Bounding Box",
        [
            (f"{bbox.get('width', 0)} x {bbox.get('height', 0)}  ({bbox.get('area', 0)} tiles)", "#1C2833", "bold"),
            (f"Efficiency: {m.get('space_efficiency_used_over_bbox', 0)*100:.0f}%", "#566573", "normal"),
        ],
    )

    label_map = {
        "residence": "Residence",
        "town_hall": "Town Hall (R=20)",
        "arctic_lodge": "Arctic Lodge (R=15)",
        "post_office": "Post Office (R=24)",
        "arctic_post_office": "Arctic Post (R=24)",
        "post_box": "Post Box (R=12)",
        "trade_union": "Trade Union (R=15)",
        "power_plant": "Oil Power Plant",
        "clockmaker": "Clockmakers (7x5)",
        "glassmaker": "Glassmakers (6x4)",
        "warehouse": "Warehouse (5x5)",
    }
    has_power = bool(layout.power_entries or any(b.kind == "power_plant" for b in layout.buildings))
    b_lines = [
        (f"{v} x {label_map.get(k, k)}", "#1C2833", "bold" if k in ("residence", "clockmaker", "glassmaker") else "normal")
        for k, v in counts.items()
    ]
    road_label = "Paved Road" if has_power else "Road"
    b_lines.append((f"{m.get('road_tiles', 0)} x {road_label}", "#566573", "normal"))
    if layout.railways:
        b_lines.append((f"{len(layout.railways)} x Railway", "#546E7A", "normal"))
    y = draw_card(y, 0.052 + 0.026 * len(b_lines), "Buildings", b_lines)

    # Power card with compact gradient bar (only when layout has power)
    if has_power:
        power_card_h = 0.14
        p_lines = [
            (f"Max Reach: {max_pd} / 71", "#1C2833", "bold"),
        ]
        if m.get("max_factory_warehouse_road_distance") is not None:
            p_lines.append((f"Max WH Dist: {m['max_factory_warehouse_road_distance']} tiles", "#1E8449", "bold"))
        else:
            p_lines.append((f"Margin: +{71 - max_pd} tiles", "#1E8449", "bold"))
        y_after_p = draw_card(y, power_card_h, "Power & Logistics", p_lines)
        bar_x0, bar_w, bar_y, bar_h = 0.08, 0.84, y - power_card_h + 0.022, 0.016
        n_steps = 40
        for i in range(n_steps):
            seg = patches.Rectangle(
                (bar_x0 + bar_w * i / n_steps, bar_y),
                bar_w / n_steps + 0.002,
                bar_h,
                facecolor=POWER_CMAP(i / (n_steps - 1)),
                edgecolor="none",
                transform=ax_info.transAxes,
            )
            ax_info.add_patch(seg)
        ax_info.text(bar_x0, bar_y - 0.005, "0", color="#566573", fontsize=7.5, va="top", ha="left", transform=ax_info.transAxes)
        ax_info.text(bar_x0 + bar_w, bar_y - 0.005, "71", color="#566573", fontsize=7.5, va="top", ha="right", transform=ax_info.transAxes)
        y = y_after_p
    else:
        y = draw_card(
            y,
            0.075,
            "Power Grid",
            [("N/A (No Electricity)", "#566573", "normal")],
        )

    # Compact Tree / Orchard coverage card (when present in metadata)
    tc = layout.metadata.get("tree_coverage")
    if tc:
        y = draw_card(
            y,
            0.105,
            "Tree / Orchard Area",
            [
                (f"Min Free: {tc['min_pct']:.1f}% ({tc['min_free']}/{tc['req_100']})", "#1E8449", "bold"),
                (f"Repeat Pitch: {layout.metadata.get('repeat_x', '-')} tiles", "#566573", "normal"),
            ],
        )

    # Compact Production I/O card (for factory layouts)
    ps = report.production_summary
    if ps and ps.get("net_per_min"):
        io_lines = []
        for g, val in ps["net_per_min"].items():
            # Use ASCII English name in parentheses for clean matplotlib rendering
            short_g = g.split("(")[1].rstrip(")") if "(" in g else g
            if abs(val) < 1e-3:
                io_lines.append((f"= {short_g}: balanced", "#566573", "normal"))
            elif val < 0:
                io_lines.append((f"IN  {short_g}: {abs(val):.1f}/m", "#C0392B", "bold"))
            else:
                io_lines.append((f"OUT {short_g}: +{val:.1f}/m", "#1E8449", "bold"))
        draw_card(y, 0.052 + 0.026 * len(io_lines), "Production I/O (200%)", io_lines)

    plt.savefig(out_path, dpi=180, bbox_inches="tight", facecolor="#FFFFFF")
    plt.close(fig)
    return out_path
