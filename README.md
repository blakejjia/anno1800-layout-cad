# Anno 1800 Layout CAD & Optimizer

An open-source **2D CAD Design Checker, Production Database, and Exact CP-SAT Layout Optimizer** for **Anno 1800**.

## Features

1. **Complete Anno 1800 Game Database (`data/processed/`)**
   - Built directly from official community-extracted game files:
     - `AnnoDesigner/anno-designer` (`presets.json` v5.1): **897 buildings** with exact footprints (`width x height`), GUIDs, circular influence radii, road ranges, and English/Chinese localizations.
     - `NiHoel/Anno1800Calculator` (`params.js`): **219 production factories** (exact `tpmin` / cycle seconds, inputs/min, outputs/min, workforce, maintenance, tractor/fertilizer module flags), **267 products**, **144 specialist items**, and **4 power plants**.
   - Curated index of **125 range buildings** (`range_buildings.json`), including Town Hall (`4x4`, `R=20`), Trade Union (`4x4`, `R=15`), Post Office (`6x4`, `R=24`), Post Box (`1x1`, `R=12`), and Oil/Gas Power Plants (`71` / `85` paved road tiles).

2. **CAD Design Checker & Production I/O Engine (`src/anno_cad/validator.py`)**
   - Hard-constraint validation:
     - Zero tile overlap (building-building & building-road)
     - Road adjacency for all buildings
     - Global road network connectivity
     - Exact Anno 1800 circular influence coverage (`center-to-center <= R`)
     - Multi-source BFS power-grid road-distance verification (`<= 71` paved road tiles)
   - Production chain I/O aggregator (`inputs_per_min`, `outputs_per_min`, `net_per_min`, workforce & maintenance).

3. **2D CAD Renderer & Anno Designer Exporter (`renderer.py`, `exporter.py`)**
   - Renders high-resolution 2D CAD blueprints (`.png`) with gridlines, power-distance road heatmap, dashed influence circles, and telemetry panel.
   - Exports directly to **Anno Designer (`.ad`)** JSON and structured CAD JSON reports.

4. **Exact CP-SAT Residential Optimizer (`src/anno_cad/optimizers/residential.py`)**
   - Uses **Google OR-Tools CP-SAT** with an exact spanning-tree road-distance formulation to maximize `3x3` residences covered simultaneously by:
     - **Town Hall (`4x4`, `R=20`)**
     - **Post Office (`4x6`, `R=24`)** or **Post Box (`1x1`, `R=12`)**
     - **Single-side external Power Grid connection** (100% electrified within paved road limit `71`)

## Latest Optimization Results

| Scenario | Residences (`3x3`) | Road Tiles | Max Power Road Dist | Remaining Lead-in Budget | CAD Valid |
| --- | ---: | ---: | ---: | ---: | :---: |
| **Town Hall (R=20) + Post Office (R=24) + Single-Side Power** | **108** | 253 | **50 / 71** | **21 tiles** | PASS |
| **Town Hall (R=20) + Post Box (R=12) + Single-Side Power** | **42** | 97 | **34 / 71** | **37 tiles** | PASS |

### Blueprint Preview (Town Hall + Post Office + Single-Side Power — 108 Residences)

![Town Hall + Post Office + Single-Side Power](outputs/residential_th_post_power/th_post_office_optimal.png)

## Quick Start

```powershell
# 1. Rebuild database from raw game extracts
.\.venv\Scripts\python.exe scripts/build_database.py

# 2. Run CAD unit tests
.\.venv\Scripts\python.exe tests/test_cad.py

# 3. Run the CP-SAT residential optimizer
.\.venv\Scripts\python.exe scripts/optimize_residential.py
```

## Project Structure

```text
anno1800-layout-cad/
├── data/
│   └── processed/           # Unified Anno 1800 buildings, factories, products, items, range_buildings
├── scripts/
│   ├── build_database.py    # Builds processed JSON database from presets.json & params.js
│   └── optimize_residential.py
├── src/anno_cad/
│   ├── database.py          # Game database query layer
│   ├── models.py            # Layout, PlacedBuilding, PowerEntry, ValidationReport
│   ├── validator.py         # CAD Design Checker & Production I/O calculator
│   ├── renderer.py          # High-DPI 2D CAD PNG renderer
│   ├── exporter.py          # Anno Designer (.ad) & JSON exporters
│   └── optimizers/
│       └── residential.py   # CP-SAT residential optimizer
├── outputs/
│   └── residential_th_post_power/
└── tests/
    └── test_cad.py
```
