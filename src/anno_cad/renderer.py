"""High-resolution 2D CAD Blueprint PNG renderer for Anno 1800 layouts."""

from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches

from .models import Layout, ValidationReport

KIND_COLORS: dict[str, tuple[str, str]] = {
    "residence": ("#4A90D9", "#1E4B7A"),
    "town_hall": ("#F5A623", "#8B5700"),
    "post_office": ("#2ECC71", "#146B3A"),
    "post_box": ("#27AE60", "#145A32"),
    "trade_union": ("#9B59B6", "#4A235A"),
    "power_plant": ("#E74C3C", "#78281F"),
    "factory": ("#E67E22", "#7E3E0B"),
    "warehouse": ("#1ABC9C", "#0E6251"),
    "public": ("#F1C40F", "#7D6608"),
}

RADIUS_COLORS: dict[str, str] = {
    "town_hall": "#F39C12",
    "post_office": "#27AE60",
    "post_box": "#2ECC71",
    "trade_union": "#8E44AD",
}


def render_layout_png(
    layout: Layout,
    report: ValidationReport,
    out_path: Path | str,
    title: str | None = None,
) -> Path:
    """Render a crisp 2D CAD blueprint with grid, buildings, roads, radii, and telemetry."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    min_x, min_y, max_x, max_y = layout.bounding_box()
    pad = 2
    x0, x1 = min_x - pad, max_x + 1 + pad
    y0, y1 = min_y - pad, max_y + 1 + pad

    fig = plt.figure(figsize=(15, 11), dpi=160, facecolor="#141820")
    gs = fig.add_gridspec(1, 2, width_ratios=[3.2, 1.15], wspace=0.06)
    ax = fig.add_subplot(gs[0])
    ax_info = fig.add_subplot(gs[1])

    ax.set_facecolor("#1B212C")
    ax.set_aspect("equal")
    ax.set_xlim(x0, x1)
    ax.set_ylim(y1, y0)  # Top-down grid coordinates

    # Draw subtle 1x1 grid
    for gx in range(x0, x1 + 1):
        lw = 0.6 if gx % 5 == 0 else 0.25
        alpha = 0.28 if gx % 5 == 0 else 0.12
        ax.axvline(gx, color="#95A5A6", linewidth=lw, alpha=alpha, zorder=1)
    for gy in range(y0, y1 + 1):
        lw = 0.6 if gy % 5 == 0 else 0.25
        alpha = 0.28 if gy % 5 == 0 else 0.12
        ax.axhline(gy, color="#95A5A6", linewidth=lw, alpha=alpha, zorder=1)

    # Draw roads (colored by power distance if available)
    max_pdist = max(report.road_power_distances.values(), default=1) or 1
    cmap = plt.get_cmap("YlOrRd")
    for rx, ry in layout.roads:
        d = report.road_power_distances.get((rx, ry))
        if d is not None:
            # Map 0..71 to warm yellow->orange->red
            norm = min(1.0, d / 71.0)
            rcolor = cmap(0.15 + 0.7 * norm)
        else:
            rcolor = "#7F8C8D"
        rect = patches.Rectangle(
            (rx, ry),
            1,
            1,
            facecolor=rcolor,
            edgecolor="#2C3E50",
            linewidth=0.35,
            alpha=0.88,
            zorder=2,
        )
        ax.add_patch(rect)

    # Draw power entry markers
    for pe in layout.power_entries:
        ax.plot(
            pe.x + 0.5,
            pe.y + 0.5,
            marker="P",
            markersize=12,
            color="#FFFF00",
            markeredgecolor="#000000",
            markeredgewidth=1.2,
            zorder=8,
        )
        ax.text(
            pe.x + 0.5,
            pe.y - 0.5,
            "POWER IN",
            color="#FFEE58",
            fontsize=8,
            fontweight="bold",
            ha="center",
            va="bottom",
            zorder=9,
        )

    # Draw buildings
    for b in layout.buildings:
        fc, ec = KIND_COLORS.get(b.kind, ("#BDC3C7", "#2C3E50"))
        rect = patches.Rectangle(
            (b.x, b.y),
            b.width,
            b.height,
            facecolor=fc,
            edgecolor=ec,
            linewidth=1.3 if b.kind != "residence" else 0.9,
            alpha=0.92,
            zorder=4,
        )
        ax.add_patch(rect)
        cx, cy = b.center
        if b.kind == "residence":
            pdist = report.building_power_distances.get(b.id)
            lbl = f"{pdist}" if pdist is not None else "H"
            ax.text(
                cx,
                cy,
                lbl,
                color="#FFFFFF",
                fontsize=6.2,
                fontweight="bold",
                ha="center",
                va="center",
                zorder=5,
            )
        else:
            short = b.label or b.kind.upper()
            ax.text(
                cx,
                cy,
                short,
                color="#FFFFFF",
                fontsize=7.5,
                fontweight="bold",
                ha="center",
                va="center",
                zorder=6,
            )

    # Draw circular influence radii
    for b in layout.buildings:
        if b.influence_radius > 0:
            cx, cy = b.center
            rc = RADIUS_COLORS.get(b.kind, "#FFFFFF")
            circ = patches.Circle(
                (cx, cy),
                b.influence_radius,
                fill=False,
                edgecolor=rc,
                linewidth=2.0,
                linestyle="--",
                alpha=0.9,
                zorder=7,
            )
            ax.add_patch(circ)

    ax.set_title(
        title or layout.name,
        color="#ECF0F1",
        fontsize=13,
        fontweight="bold",
        pad=10,
    )
    ax.tick_params(colors="#95A5A6", labelsize=8)

    # Right telemetry panel
    ax_info.set_facecolor("#1B212C")
    ax_info.axis("off")

    m = report.metrics
    counts = m.get("counts_by_kind", {})
    bbox = m.get("bounding_box", {})
    status_str = "PASS (ALL HARD RULES OK)" if report.valid else f"FAIL ({len(report.issues)} issues)"
    status_color = "#2ECC71" if report.valid else "#E74C3C"

    lines = [
        ("CAD DESIGN CHECK", "#ECF0F1", 12, "bold"),
        (status_str, status_color, 10, "bold"),
        ("", "#FFFFFF", 6, "normal"),
        ("BUILDING COUNTS", "#F39C12", 10, "bold"),
    ]
    for k, v in counts.items():
        lines.append((f"  {k}: {v}", "#DCE4EC", 9.5, "normal"))

    lines.extend([
        ("", "#FFFFFF", 6, "normal"),
        ("SPACE & ROAD METRICS", "#F39C12", 10, "bold"),
        (f"  Bounding Box: {bbox.get('width',0)} x {bbox.get('height',0)} ({bbox.get('area',0)} tiles)", "#DCE4EC", 9, "normal"),
        (f"  Road Tiles: {m.get('road_tiles', 0)}", "#DCE4EC", 9, "normal"),
        (f"  Building Tiles: {m.get('building_tiles', 0)}", "#DCE4EC", 9, "normal"),
        (f"  Residence / Used: {m.get('residence_tile_ratio_over_used', 0)*100:.1f}%", "#DCE4EC", 9, "normal"),
        (f"  Used / BBox: {m.get('space_efficiency_used_over_bbox', 0)*100:.1f}%", "#DCE4EC", 9, "normal"),
        ("", "#FFFFFF", 6, "normal"),
        ("POWER & COVERAGE", "#F39C12", 10, "bold"),
        (f"  Max House Power Dist: {m.get('max_building_power_road_distance')} / 71", "#DCE4EC", 9, "normal"),
        (f"  Remaining Lead-in Budget: {71 - (m.get('max_building_power_road_distance') or 0)} tiles", "#2ECC71", 9, "bold"),
    ])

    for rk, cov in m.get("coverage", {}).items():
        lines.append(
            (
                f"  {rk}: {cov['covered']}/{cov['total']} (max r={cov['max_center_distance']})",
                "#DCE4EC",
                9,
                "normal",
            )
        )

    lines.extend([
        ("", "#FFFFFF", 6, "normal"),
        ("LEGEND", "#F39C12", 10, "bold"),
        ("  Blue 3x3 = Residence (number = power dist)", "#4A90D9", 8.5, "normal"),
        ("  Orange 4x4 = Town Hall (R=20)", "#F5A623", 8.5, "normal"),
        ("  Green 6x4 = Post Office (R=24)", "#2ECC71", 8.5, "normal"),
        ("  Yellow-Red 1x1 = Paved Road (Power Dist)", "#F1C40F", 8.5, "normal"),
        ("  Yellow '+' = Single-Side Power Entry", "#FFEE58", 8.5, "normal"),
    ])

    y_pos = 0.97
    for text, color, fs, weight in lines:
        ax_info.text(
            0.05,
            y_pos,
            text,
            color=color,
            fontsize=fs,
            fontweight=weight,
            va="top",
            ha="left",
            transform=ax_info.transAxes,
        )
        y_pos -= 0.036 if text else 0.018

    plt.savefig(out_path, dpi=160, bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    return out_path
