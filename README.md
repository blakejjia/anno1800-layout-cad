# Anno 1800 Layout CAD & Optimizer

An open-source **2D CAD Design Checker, Production Database, and Exact CP-SAT Layout Optimizer** for **Anno 1800**.

## Features

1. **Complete Anno 1800 Game Database (`data/processed/` & `data/icons/`)**
   - Built directly from official community-extracted game files:
     - `AnnoDesigner/anno-designer` (`presets.json` v5.1): **897 buildings** with exact footprints (`width x height`), GUIDs, circular influence radii, road ranges, official `A7_*.png` icons (`data/icons/`), and English/Chinese localizations.
     - `NiHoel/Anno1800Calculator` (`params.js`): **219 production factories** (exact `tpmin` / cycle seconds, inputs/min, outputs/min, workforce, maintenance, tractor/fertilizer module flags), **267 products**, **144 specialist items**, and **4 power plants**.
   - Curated index of **125 range buildings** (`range_buildings.json`).

2. **CAD Design Checker & Production I/O Engine (`src/anno_cad/validator.py`)**
   - Hard-constraint validation:
     - Zero tile overlap (building-building & building-road)
     - Road adjacency for all buildings & global road connectivity
     - Exact Anno 1800 circular influence coverage (`center-to-center <= R`)
     - Multi-source BFS power-grid road-distance verification (`<= 71` paved road tiles)
   - Production chain I/O aggregator (`inputs_per_min`, `outputs_per_min`, `net_per_min`, workforce & maintenance).

3. **Anno Designer Style HD 2D CAD Renderer (`src/anno_cad/renderer.py`)**
   - Crisp light-mode 1x1 grid with official Anno 1800 building icons, seamless power-distance road gradient, dashed influence circles, and minimal summary cards.
   - Exports directly to **Anno Designer (`.ad`)** JSON and structured CAD JSON reports.

4. **Exact CP-SAT Residential Optimizer for All 4 Regional Systems (`src/anno_cad/optimizers/residential.py`)**
   - **Old World / Cape Trelawney**: Town Hall (`4x4`, `R=20`) + Post Office (`4x6`, `R=24`) + Single-Side Power (`<= 71`) — **108 residences**
   - **New World**: Town Hall (`4x4`, `R=20`) + New World Post Office (`4x6`, `R=24`) + Single-Side Power (`<= 71`, *New World Rising* DLC) — **108 residences**
   - **Enbesa (Africa)**: Town Hall (`4x4`, `R=20`), no Post Office, no Electricity — **111 residences**
   - **The Arctic**: Arctic Lodge (`4x4`, `R=15`) + Arctic Post Office (`3x4`, `R=24`, road reach `<= 25`), no Electricity — **50 shelters**

## Quick Start

```powershell
# 1. Rebuild database from raw game extracts
.\.venv\Scripts\python.exe scripts/build_database.py

# 2. Generate optimal residential blueprints for all 4 regions (outputs to ./outputs/regions/)
.\.venv\Scripts\python.exe scripts/optimize_all_regions.py
```
