# CycloRoute — Project Synopsis

A Python desktop application that analyzes cycling routes using real physics (gradient, rolling resistance, aerodynamic drag), current wind data from public weather APIs, and user-reported local knowledge (such as a waterlogged section of road). Built with Python, SQLite, and PySide6 as a ten-day mentored learning project on openSUSE Tumbleweed, with the goal of understanding every line of source code.

---

## 1. Title

**CycloRoute** — a deterministic cycling-route effort analyzer with a PySide6 desktop front-end, a SQLite persistence layer, and a future-facing per-chunk data logger for predictive modeling.

---

## 2. Objective

The primary objective of CycloRoute is to estimate, for a given cycling trip between two named places, the total mechanical energy the rider must deliver and the trip's total time. The route is fetched from a public routing service, broken into roughly 500 m chunks, classical mechanics is applied to each chunk, and the results are aggregated.

A secondary objective is to record every analysis run, chunk by chunk, into a SQLite database. This accumulated data becomes a future training set for predictive modeling without disturbing the deterministic physics engine.

A third objective, equal in weight to the other two, is pedagogical. Every line of source code was written by the student under mentor guidance. Each design decision, formula, and Python idiom was explained and understood before being committed.

The deliverable is a working desktop application plus a clean, modular, well-tested codebase. It can be extended with a map widget or a machine-learning layer without rewrites.

---

## 3. Problem and Solution

**Problem.** A cyclist planning a trip from one town to another usually has only the trip's total distance and a rough idea of elevation. They have no easy way of knowing how much energy the trip will demand, how long it will take at a chosen speed, or where the headwinds, climbs, and rough surfaces will make the hardest sections.

Public routing services give the polyline. Public weather services give the wind at a point. Neither combines the two into a per-segment effort estimate. Neither accounts for the rider's local knowledge that a particular road is waterlogged after rain or recently paved. Commercial cycling computers solve this for the rider who already owns the hardware, but not for the rider planning a trip at a desk.

**Solution.** CycloRoute combines four free public APIs with a deterministic physics engine written in pure Python and a SQLite database. The APIs are Photon for place-name geocoding, OSRM for the bicycle route between two coordinates, Open-Meteo for current wind and for elevation, and OpenTopoData as an elevation fallback. The database stores both local user reports and per-chunk analysis logs.

The user enters a start place and a destination, picks candidates from a dropdown, chooses a default surface, a rider mass, and a cruising speed. The application returns the total distance, total energy in kilojoules, total time in minutes, and a per-chunk table. The table shows the gradient, surface, wind, three forces, power, and time of each segment.

Local reports override the default surface within 300 m of the report's location. Resolved reports are kept with `is_active = 0` rather than deleted, so the database becomes a historical record rather than a temporary cache.

---

## 4. Architecture

The project is deliberately split into modules with one job each, and dependencies only flow downward. Importing a module has no side effects: no module writes to the database, calls the network, or creates a window at import time.

```
                       ┌──────────┐
                       │  main.py │   starts app, creates tables, shows window
                       └────┬─────┘
                            │
                       ┌────▼─────┐
                       │  gui.py  │   PySide6 window, Analysis + Local reports tabs,
                       │          │   background Worker (QThread) so UI never freezes
                       └────┬─────┘
                            │
                       ┌────▼──────┐
                       │ analysis.py│  builds chunks, runs the whole pipeline
                       └────┬──────┘
              ┌─────────────┼──────────────┐
              │             │              │
        ┌─────▼─────┐ ┌─────▼──────┐ ┌─────▼──────┐
        │ physics.py │ │ api_handler│ │ database.py│
        │   forces,  │ │   network  │ │  SQLite    │
        │   geometry │ │   calls    │ │  read/write│
        └────────────┘ └────────────┘ └────────────┘
```

The dependency rule — lower modules never import higher ones — keeps the physics engine pure (no I/O, no global state). This makes it testable in isolation and lets a future ML layer sit beside it without changing it. The route cache (`data/route_cache.json`) sits beside the database and removes all elevation calls on a re-run of the same trip.

---

## 5. Physics and Engineering Concepts

For each chunk of road, with rider-plus-bike mass `m`, gradient angle `θ = atan(gradient / 100)` (gradient is given as a percentage, so it is divided by 100 before the arctangent), gravitational acceleration `g = 9.81 m/s²`, and relative air speed `v_rel = v_bike − wind · cos φ`, the three resisting forces are:

| Force        | Formula                          | Why |
|--------------|----------------------------------|-----|
| Gravity      | `F_gravity = m · g · sin θ`     | The component of weight along the slope. Sign-aware: negative (assisting) downhill, positive (resisting) uphill. |
| Rolling      | `F_rolling = Crr · m · g · cos θ` | Resistance at the contact patch. `Crr` depends on the surface (0.004 asphalt, 0.008 gravel, 0.012 mud, etc., from the `SURFACE_CRR` dictionary). The `cos θ` factor projects weight onto the normal of the road, which matters on steep gradients. |
| Aerodynamic  | `F_aero = ½ · ρ · Cd · A · v_rel²` | The standard drag equation with `ρ = 1.225 kg/m³` (sea-level air), `Cd = 0.9`, `A = 0.4 m²` (an upright cyclist). `v_rel` is the bike speed minus the wind component along the direction of travel. |

A few engineering details are worth recording. `φ` is the angle between the direction of travel (the chunk's bearing) and the direction the wind is blowing **towards**. Weather APIs report where wind comes **from**, so the wind direction is flipped by 180° before computing `φ`. The angle difference is normalized to the range `−180..180` with `(diff + 180) % 360 − 180`, which keeps the sign meaningful and the magnitude comparable.

The pedaling force is `max(total, 0)`. Coasting downhill costs no energy, and braking is ignored because a commuter cyclist rarely brakes for long enough to matter at the chunk scale. Energy is `E = F · length`, time is `t = length / speed`, and power is `P = E / t` (joules per second = watts). The total trip energy is the sum of chunk energies; the total time is the sum of chunk times.

The route is split into roughly 500 m chunks for two engineering reasons. First, the elevation data has roughly 90 m horizontal resolution, so smaller chunks would make the gradient noisy. Second, the wind is sampled once every 5 km (because weather models are coarser than that). A chunk much smaller than about 500 m would be assigned wind from a block that has no real relationship to the road surface the rider is on.

The haversine formula gives the great-circle distance between two `(lat, lon)` pairs in meters, and a separate `bearing()` function returns the initial compass bearing in degrees. Both feed `build_chunks()`.

---

## 6. Database Schema

`data/cycloroute.db` is SQLite. Tables in active use today:

| Table          | Columns                                                                 | Purpose |
|----------------|-------------------------------------------------------------------------|---------|
| `routes`       | `id, name, start_point, end_point`                                     | One row per analysis run; `id` is referenced by `segment_logs`. |
| `segment_logs` | `id, route_id, chunk_index, length, gradient, surface, wind_speed, wind_direction, rider_mass, v_bike, force_gravity, force_rolling, force_aero, power, time_s, logged_at` | One row per chunk per run; all chunks of one run share `logged_at`, grouping them into a run. Future ML dataset. |
| `local_reports`| `id, label, lat, lon, surface, note, reported_at, is_active`           | User-reported surface changes. Resolved reports keep `is_active = 0`, never deleted. |

Legacy tables from the Day 1 design (`segments`, `conditions`, `local_knowledge`) are kept in the schema with working insert and read functions. The current GUI flow writes only to the three above. All queries use `?` placeholders (parameterized), never f-strings, to prevent SQL injection. `INTEGER PRIMARY KEY` auto-increments, and `cursor.lastrowid` returns the new id after an insert. `executemany` with a single connection and a single commit gives the all-or-nothing insert behavior that the data logger needs.

---

## 7. Software Used

**Editor and tooling.** JetBrains Toolbox manages the PyCharm and DataGrip installations. It is downloaded as an AppImage from jetbrains.com and is not packaged by any Linux distribution. PyCharm is used for all source code. DataGrip is used to run SQL against `data/cycloroute.db` (an SQLite data source pointing at the file). Both are updated by JetBrains Toolbox, independently of the OS.

**Language and environment manager.** The project runs on Python 3.13+ managed by `uv`, the Astral package manager. `uv` creates and owns the `.venv` directory; the system Python is not used at runtime. The lockfile `uv.lock` makes installs reproducible across machines and across reinstallations.

**Python packages (from `pyproject.toml`).**

| Package   | Version   | Purpose |
|-----------|-----------|---------|
| `numpy`   | `>=2.5.4` | Array math used in vector and matrix operations in `physics.py` and `analysis.py`. |
| `pandas`  | `>=3.0.6` | Tabular data handling for chunk summaries and the GUI table model. |
| `pyside6` | `>=6.12.0`| Qt 6 bindings for Python; provides the window, the tabs, the table view, and the `QThread` worker that runs network calls off the UI thread. |
| `requests`| `>=2.34.2`| HTTP client for all four public APIs (Photon, OSRM, Open-Meteo, OpenTopoData). |

`sqlite3` is part of Python's standard library and is not listed as a dependency. `unittest` is used for the test suite and is also in the standard library.

**System libraries.** PySide6's `xcb` Qt platform plugin needs `libxcb-cursor0` on Linux. Without it the app fails to start with "Could not load the Qt platform plugin xcb". On openSUSE Tumbleweed the package is named `libxcb-cursor0`.

---

## 8. Day-by-Day Plan

The project followed a ten-day mentored plan. All ten days are complete.

| Day | Work done |
|-----|-----------|
| 0   | Project setup: PyCharm project with `uv`, four module files (`main.py`, `physics.py`, `api_handler.py`, `database.py`), system `-devel` packages installed, first git commit. |
| 1   | Database schema design in plain words, then `create_tables()` in `database.py`. Environmental data is a timestamped snapshot, not live. |
| 2   | SQLite insert and read functions in `database.py` using `?` parameterized queries, `cursor.lastrowid`, `executemany`. Bug: stray module-level inserts ran on every import and duplicated route rows. |
| 3   | Physics engine in `physics.py`: gravitational, rolling, aerodynamic, plus `haversine_distance` and `bearing`. Bug: wind "blowing FROM" must be flipped 180° before comparing with bearing (caught by a wrong test: 26.68 N instead of 5.51 N). |
| 4   | API handler in `api_handler.py`: Open-Meteo for wind (multi-location), Photon for geocoding (returns candidates), OSRM for routing (bicycle profile), Open-Meteo for elevation in batches of 100, with OpenTopoData fallback. Consistent return shapes, separate `try/except` for connection errors and `status_code != 200`. |
| 5   | Route analysis in `analysis.py`: `build_segment`, `build_chunks` (~500 m), `analyze_chunk`. Route thinned to every 3rd point. Cache in `data/route_cache.json`. Test route Salem Junction to Namakkal: 82 chunks, 553–589 kJ, 143 min at 85 kg and 6 m/s. |
| 6   | Data logger: `segment_logs` table; `insert_segment_logs(rows)` uses `executemany` with one connection, one commit (all-or-nothing). Verified in DataGrip: 82 rows, one route_id, one logged_at. |
| 7   | Empty PySide6 window opens, then layout piece by piece: Analysis tab with start/destination fields, candidate dropdowns, default-surface / rider-mass / speed inputs, Analyze button. |
| 8   | Local reports tab (search a place, choose surface, add note, resolve/reactivate), summary cards, per-chunk table view. Background `QThread` Worker so network calls do not freeze the window. |
| 9   | Wiring: GUI buttons call `analysis.analyze_route`, results write to `segment_logs` and populate the table. Local reports override surface within 300 m. Error messages from `ApiError` propagate to the GUI. |
| 10  | Testing, debugging, polish. 40 offline unit tests in `tests/` (network mocked, temporary database, headless GUI). Code cleanup, this synopsis, final commit. |

---

## 9. Bugs and Lessons Learned

A few mistakes are worth recording because they were the most instructive moments of the project.

The first was a module-level side effect. Stray `insert_route(...)` calls left at the top of `database.py` ran on every import, so simply importing the module in a console created seven duplicate route rows. The fix was to move all such calls behind `if __name__ == "__main__":` or inside functions. The lesson: top-level code runs on import, and Python caches imports per console session, so the console must be restarted after editing a module.

The second was the wind direction convention. The first physics test returned a gravity-like force of 26.68 N for what should have been a near-zero-wind chunk, instead of the expected 5.51 N. The cause was that weather APIs report the direction wind is blowing **from**, while the formula needs the direction it is blowing **towards**. Flipping by 180° fixed both the test and the real runs.

The third was an elevation response of 639 points for 775 requested — the API silently dropped points it could not resolve. The fix was to key the returned elevations by `(lat, lon)` tuples in a dict and look them up, rather than assume a 1:1 list correspondence.

The fourth was HTTP 429 (rate limit) from Open-Meteo when a long route requested elevation for every route point. Three fixes together resolved this: thin the route to every 3rd point, request elevation only at chunk boundaries (roughly one point per 500 m), and batch the request in groups of 100. A 40 km route went from roughly 340 API calls to roughly 90. The cache in `data/route_cache.json` removes all elevation calls on a re-run of the same route.

The fifth was a parameter named `bearing` shadowing the `bearing()` function inside the same module. Renaming the parameter fixed it and made the code readable. The general lesson: `CREATE TABLE IF NOT EXISTS` does not alter an existing table; to add a column to a table that already exists, drop it first when adding a column.

---

## 10. Limitations and Future Work

- **Wind is the current value** at the moment of the analysis. A trip planned for a later departure would need the Open-Meteo hourly forecast for that time; the current code does not fetch it.
- **Surface is chosen by the user** as a default for the whole route and refined only by local reports. OSRM and Photon do not supply surface data; OpenStreetMap surface tags could be queried in a future version.
- **Elevation resolution is about 90 m**, which is why the route is cut into roughly 500 m chunks; smaller chunks would be noisy.
- **Public free APIs** (OSRM demo, Open-Meteo, OpenTopoData, Photon) can rate-limit or be unavailable. Self-hosting OSRM and OpenTopoData would remove the limits.
- **Wind is sampled every 5 km**, so wind that changes sharply within a block is smoothed out.
- **Comparison of alternative routes** was left out on purpose to keep the scope achievable.
- **No map view yet.** A map widget with the route colored by gradient or power would be the main visual improvement.
- **Predictive modeling on `segment_logs`** is the natural next step. The physics model stays the deterministic core, and the ML layer is only the Day 6 data-logging hook that future work will train on.

---

## 11. Bibliography

[1] Astral. *uv: an extremely fast Python package and project manager.* [Online]. Available: https://docs.astral.sh/uv/

[2] Python Software Foundation. *sqlite3 — DB-API 2.0 interface for SQLite databases.* [Online]. Available: https://docs.python.org/3/library/sqlite3.html

[3] The Qt Company. *PySide6 documentation.* [Online]. Available: https://doc.qt.io/qtforpython-6/

[4] Open-Meteo. *Open-Meteo API reference.* [Online]. Available: https://open-meteo.com/en/docs

[5] OpenTopoData. *OpenTopoData API.* [Online]. Available: https://www.opentopodata.org/

[6] Project OSRM. *OSRM API v5.* [Online]. Available: http://project-osrm.org/docs/v5.24.0/api/

[7] Komoot. *Photon geocoder.* [Online]. Available: https://github.com/komoot/photon

[8] J. C. Martin, D. L. Milliken, J. E. Cobb, K. L. McFadden, and A. R. Coggan, "Validation of a mathematical model for road cycling power," in *Engineering of Sport*, 1998, pp. 305–311.

[9] F. Grappe, R. Candau, B. Barbier, J. D. Rouillon, "Muscular activity and aerodynamic drag in cycling," *Medicine & Science in Sports & Exercise*, 1997.

[10] V. E. Battista, D. S. Sumner, and R. C. Patten, "Aerodynamics and rolling resistance of human-powered vehicles," *Human Power*, vol. 10, no. 3, 1991.

[11] JetBrains s.r.o. *JetBrains Toolbox.* [Online]. Available: https://www.jetbrains.com/toolbox-app/

[12] openSUSE Project. *openSUSE Tumbleweed.* [Online]. Available: https://en.opensuse.org/Portal:Tumbleweed

---

## 12. Where This Project Was Created and How to Replicate It

This project was built and tested entirely on **openSUSE Tumbleweed**. The environment was set up as follows. Everything below assumes a fresh Tumbleweed install with the default KDE or GNOME desktop, an active internet connection, and `sudo` rights. The package names below are the Tumbleweed names — they are not the same on Fedora, Ubuntu, Debian, or Arch, and that matters.

**System Python and build tools.** Although `uv` manages its own Python interpreter for the project, the system still needs a working C compiler, Python headers, and a few `-devel` packages so that `uv` can build source distributions when a wheel is not available. On Tumbleweed the right way is to install the `patterns-devel-base-devel_basis` pattern (a meta-package that pulls in `gcc`, `gcc-c++`, `make`, `glibc-devel`, and the other usual build tools), plus `python313-devel` for the Python headers, `libopenssl-devel` for SSL bindings, `zlib-devel` for the compression library, `libffi-devel` for the foreign-function interface used by some Python packages, and `libxcb-cursor0`. The last one is the runtime dependency for PySide6's Qt `xcb` platform plugin, without which the window fails to open.

A single command covers the system side:

```bash
sudo zypper refresh && sudo zypper install -t pattern devel_basis && sudo zypper install python313-devel libopenssl-devel zlib-devel libffi-devel libxcb-cursor0 git curl
```

**JetBrains Toolbox.** Toolbox is not packaged in the official Tumbleweed repositories; it is distributed as an AppImage by JetBrains. Download the AppImage from the JetBrains website, make it executable with `chmod +x jetbrains-toolbox-*.AppImage`, and run it. From inside the Toolbox UI, install PyCharm and DataGrip. They land under `~/.local/share/JetBrains/Toolbox/apps/`, and the Toolbox handles updates from then on; you never need `zypper` for them.

**uv.** Astral does not package `uv` for openSUSE; it is installed from Astral's own installer, which works on any Linux. The installer is fetched with `curl` and piped to `sh`, and it places the `uv` binary under `~/.local/bin/`, which is already on `PATH` in a default Tumbleweed shell. Verify with `uv --version`.

**Fetching the project.** Clone the repository into `~/PycharmProjects/Cycloroute` — the capital `C` is intentional and matches the project name in `pyproject.toml`. If you have the project as a zip, unzip it into the same path so that `pyproject.toml`, `uv.lock`, `main.py`, and the rest sit directly under `Cycloroute/`.

**Creating the virtual environment.** Inside the project directory, run `uv sync`. This reads `pyproject.toml` and `uv.lock`, creates `.venv/` under the project root, and installs the exact pinned versions of `numpy`, `pandas`, `pyside6`, and `requests`. The system Python is not touched. To start the app, run `uv run main.py` from the project root.

**Pointing PyCharm at the venv.** Open the folder in PyCharm, then Settings → Python Interpreter → Existing interpreter → point at `.venv/bin/python` inside the project (the path PyCharm auto-detects after `uv sync`). Run `main.py` from the run configuration of your choice.

**Pointing DataGrip at the database.** `data/cycloroute.db` does not exist until the first run, because `main.py` calls `create_tables()` at startup. So run the app once — opening and closing it is enough — then in DataGrip add a new SQLite data source pointing at `data/cycloroute.db`. Test the connection, and the tables are visible in the database explorer.

**Running the tests.** `uv run python -m unittest discover -s tests -t .` runs all 40 tests. Network calls are mocked, the database is a temporary file, and the GUI is run headless, so the suite works fully offline.

---

## 13. Warning — openSUSE Tumbleweed Only

Everything above — the `zypper` pattern name `devel_basis`, the package names `python313-devel`, `libopenssl-devel`, `libffi-devel`, `zlib-devel`, and `libxcb-cursor0`, the AppImage approach for JetBrains Toolbox, and the curl-installed `uv` — was written for **openSUSE Tumbleweed only**. The package names are different on other distributions, and using a wrong name will silently fail or install the wrong thing:

- On **Fedora** the same libraries are `python3.13-devel`, `openssl-devel`, `libffi-devel`, and `xcb-util-cursor`; the build-tools pattern is `@development-tools`.
- On **Ubuntu and Debian** they are `python3.13-dev`, `libssl-dev`, `libffi-dev`, and `libxcb-cursor0`; the build-tools meta-package is `build-essential`.
- On **Arch** they are `python` (with `python-pip`), `openssl`, `libffi`, `zlib`, and `xcb-util-cursor`; build tools come with `base-devel`.

The commands for `uv`, `git`, JetBrains Toolbox, and the project itself are distro-agnostic. If you are not on openSUSE Tumbleweed, check your own distribution's package list, install the matching `-devel` or `-dev` packages, and verify that a small PySide6 program opens a window before proceeding. The `libxcb-cursor0` / `xcb-util-cursor` library is the single most common cause of a silent startup failure on Linux.
