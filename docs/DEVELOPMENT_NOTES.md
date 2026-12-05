# Development Notes

## Development environment

CycloRoute was developed and tested on Fedora Silverblue, the GNOME-based Fedora Atomic Desktop, using GNOME on Wayland. The current development host reports Fedora Silverblue 45, deployment version `45.20261128.0`; older repository notes did not record which Fedora release was used earlier, so this is not a claim that every development stage used version 45.

- **Development shell:** Toolbx container named `cycloroute-dev`, keeping development packages separate from the host image.
- **Python environment:** `uv` manages the project environment from `pyproject.toml` and `uv.lock`; the project requires Python 3.13 or newer.
- **Editors:** PyCharm and DataGrip, installed through JetBrains Toolbox.
- **Project workflow:** The GUI is installed as the `cycloroute` command and started with `uv run cycloroute`; tests run with `uv run pytest`.

The former README setup guide was removed. These notes record the development environment without asking readers to run downloaded installer scripts or layer development packages onto the immutable host.

## Current implementation

- `src/cycloroute/main.py` secures the per-user data directories and log, migrates eligible files from the old `data/` directory, creates the SQLite tables, and starts the Qt application.
- The GUI has Analyse, Local knowledge, and History tabs. Route calculations run in a background thread; the history view lists the latest 50 runs and CSV export includes all segment logs.
- `src/cycloroute/analysis.py` splits routes into roughly 500 m chunks, samples elevation at chunk boundaries and wind about every 5 km, then applies local-knowledge reports and the physics model. It caches and analyses up to three route alternatives when provided by the routing service.
- Place search tries Photon before Nominatim, routing tries OpenStreetMap Routing before the OSRM public demo server, and elevation falls back from Open-Meteo to OpenTopoData. Wind data comes from Open-Meteo; unavailable wind is treated as calm and reported as a warning.
- `uv run pytest` runs the test suite in `tests/`, covering the API handler, analysis, data paths, database, GUI, physics, private files, and route ranking.

The package metadata and HTTP User-Agent currently identify the application as version `0.1.0` (`pyproject.toml` and `src/cycloroute/config.py`).

## Security corrections recorded in Git

- **`5fe1740` — Restrict permissions on local data files:** Before this change, local database, cache, log, and export files did not consistently enforce owner-only access and could inherit permissive system defaults. On a shared POSIX system, that could expose locally stored route and history data to other accounts. The `src/cycloroute/private_files.py` helpers restrict application directories to `0700` and files to `0600`, check ownership and file types, and refuse symlinks. Database files and SQLite sidecars, logs, route-cache files, CSV exports, and legacy-data migration use these safeguards; cache writes use a private temporary file and atomic replacement. These are filesystem access controls, not encryption, and the mode-bit protections are POSIX-specific.
- **`627c9d0` and `2ba5c7d` — Safer setup documentation:** `627c9d0` replaced a direct download-to-shell installer example with a version-pinned download that readers could inspect before execution. `2ba5c7d`, whose commit message says “fixing security vulnerabilities,” removed the older README setup guide. Its diff changes documentation only; it does not contain another application-code security fix.

## Problems encountered and solutions

| Problem | Solution |
|---|---|
| Weather APIs report wind direction as where wind comes from, while the physics model needs the direction it blows toward. | Convert the direction in `aerodynamic_drag()` before calculating relative wind. |
| Requesting elevation for every route point risked API rate limits. | Sample elevation at chunk boundaries, batch requests, and sample wind about every 5 km. |
| `CREATE TABLE IF NOT EXISTS` does not add columns to an existing SQLite table. | Migrate older schemas by adding missing columns. |
| Network requests made the GUI appear frozen. | Run analysis in a `QThread` so the window remains responsive. |
| Place names such as “Salem” can refer to multiple locations. | Present search results so the user can choose the intended place. |
| Scattered numeric constants made behavior hard to inspect and tune. | Keep route, request, and model constants in `src/cycloroute/config.py`. |
| Comparing alternatives by distance alone would miss differences in climbing and surface cost. | Analyze and cache candidate routes, then rank them by normalized time and pedalling energy with an explanation for each result. |

## Things I learned

- Free APIs have rate limits, so I need to be careful about how many requests I make.
- Using a cache file to save route data helps avoid repeated API calls.
- SQLite is easy to use for saving data locally — no server needed.
- PySide6 (Qt) is powerful but has a lot to learn. The signal/slot system took time to understand.
- Writing tests early helps catch bugs like the wind direction issue.
- It's better to put all constants in one file (`src/cycloroute/config.py`) instead of hardcoding them everywhere.
- Toolbx suits development on an immutable desktop because development packages can stay separate from the host image.
- Private local data needs explicit permission checks; default file-creation permissions should not be assumed to be restrictive.
