<a id="top"></a>

<div align="center">

<h1>CycloRoute</h1>

<h3>A physics-based cycling route analyser</h3>

<p>Compare cycling routes by estimated riding time and pedalling energy, with terrain, road surface, and wind in the model.</p>

<p>
  <img src="https://img.shields.io/badge/Python-3.13%2B-3776AB?style=for-the-badge&amp;logo=python&amp;logoColor=white" alt="Python 3.13+">
  <img src="https://img.shields.io/badge/GUI-PySide6-41CD52?style=for-the-badge&amp;logo=qt" alt="PySide6">
  <img src="https://img.shields.io/badge/Tests-pytest-2EA44F?style=for-the-badge" alt="pytest">
</p>

<p><strong>By S. Raghuveer</strong> · Class 11 Computer Science Project</p>

</div>

---

### On this page

[Overview](#what-it-does) · [Quick start](#quick-start) · [How it works](#how-it-works) · [Route ranking](#route-comparison-and-ranking) · [Features](#main-features) · [Physics](#physics-formulas-used) · [Tools and services](#software-used) · [Project structure](#project-structure) · [Limitations](#limitations) · [Local data](#local-data) · [Development notes](docs/DEVELOPMENT_NOTES.md) · [Security](docs/SECURITY.md) · [References](#references)

---

## What it does

Normal map apps only tell you the distance and travel time of a route. But for a cyclist, a flat 60 km ride and a hilly 60 km ride feel completely different. CycloRoute estimates how much **energy** and **time** a cycling route actually takes by considering:

- **Terrain** — gravity on slopes (uphill costs more, downhill is easier)
- **Road surface** — rolling resistance differs a lot between asphalt, mud, sand, etc.
- **Wind** — a headwind costs far more than a tailwind saves because air drag grows with the square of speed
- **Local knowledge** — riders can report problems like waterlogged roads or potholes, and the app adjusts the calculation for those areas

## Quick start

CycloRoute requires Python 3.13 or newer and [uv](https://docs.astral.sh/uv/). From the project directory, install the application and development dependencies, then launch it:

```bash
uv sync --dev
uv run cycloroute
```

You can also launch it with `uv run main.py`. Run the offline test suite with `uv run pytest`. Route analysis needs an internet connection to access the public mapping, elevation, and weather services listed below.

## How it works

The user enters a starting place and a destination. The app fetches a cycling route between them, splits it into chunks of about 500 m, and for each chunk calculates three forces the cyclist works against:

To avoid spelling mistakes, type each place and press Enter, then choose the correct suggestion from the dropdown before analysing. The chosen suggestions provide the exact coordinates used for routing.

1. **Gravitational resistance** — the component of weight along the slope
2. **Rolling resistance** — tyre and surface friction
3. **Aerodynamic drag** — air resistance, adjusted for wind direction and speed

From these forces, the app calculates the time, energy, and power for each chunk, then adds them up for the total route.

The whole route is analysed in the background (using a separate thread) so the window doesn't freeze while it's fetching data from the internet.

## Route comparison and ranking

CycloRoute requests up to three cycling-route alternatives. It tries OpenStreetMap Routing first and the OSRM public demo server second if the first service fails or returns no usable route; a connection failure is reported. The alternatives are ranked using an equal-weight score: 50% min-max-normalised riding time and 50% min-max-normalised pedalling energy. Lower scores rank first; ties favour lower energy, then lower time. Distance is shown in the table but is not part of the score. Each row includes climb and a short explanation based on the estimated route totals.

The selected speed is fixed for the physics model, so time differences mostly follow route distance; climbing changes estimated energy rather than the modelled speed. Local-knowledge reports can reduce speed for affected chunks. The app caps requests at `MAX_ROUTES = 3`; either routing service may return fewer alternatives, including just one, so the table may contain fewer than three rows.

### The pipeline in simple terms

```
Place names → Search coordinates → Get cycling route → Split into chunks
→ Get elevation data → Calculate gradient → Get wind data
→ Apply local knowledge → Calculate forces, time, energy → Save to database → Show results
```

## Main features

- **Physics engine** (`cycloroute/physics.py`) — calculates all the forces. It has no input/output code, so it's easy to test independently.
- **Route analysis** (`cycloroute/analysis.py`) — puts everything together: builds chunks, gets wind data, applies local knowledge, and runs the physics.
- **Local knowledge** — in the Local knowledge tab, users can add reports for waterlogging, potholes, loose gravel, or roadworks at a latitude/longitude and a 10 m–10 km radius; notes are optional and reports can be removed. Reports stay on the device. Matching chunks use a less favourable surface and/or reduced speed during analysis.
- **Data logging** — every analysed alternative is saved to a SQLite database. The History tab lists the 50 most recent runs, reloads a run's chunk details, and exports segment logs to CSV.
- **GUI** (`cycloroute/gui.py`) — three tabs: Analyse, Local knowledge, and History. Includes an elevation profile graph and a per-chunk results table, with a translucent rounded-card interface.
- **Error handling** — place search, routing, and elevation have fallback services; if wind data is unavailable, the run uses calm wind and shows a warning. Network errors identify the service that failed.
- **Private local data** — application data is stored in per-user directories, with owner-only permissions on POSIX systems.
- **Tests** — pytest coverage includes physics calculations, database operations, API failure handling, route ranking, private-file protections, and GUI behavior.

## Physics formulas used

These are based on Class 11 NCERT Physics (Laws of Motion, Work Energy and Power):

| Force | Formula |
|---|---|
| Gravitational resistance | Fg = m × g × sin(θ) |
| Rolling resistance | Fr = Crr × m × g × cos(θ) |
| Aerodynamic drag | Fa = ½ × ρ × Cd × A × v_rel × abs(v_rel) |

Where g = 9.81 m/s², θ is the slope angle, Crr depends on the road surface, ρ is air density (1.225 kg/m³), Cd is the drag coefficient (0.9), A is frontal area (0.4 m²), and v_rel is the signed component of the bicycle's speed relative to the air along the travel direction. A tailwind can therefore provide assistance in the model.

For each chunk:
- Pedal force = max(Fg + Fr + Fa, 0) — downhill chunks coast, so pedal force is zero
- Time = distance / speed
- Energy = force × distance
- Power = energy / time

## Software used

| Tool | Purpose |
|---|---|
| Python 3.13+ | Programming language |
| PySide6 | GUI framework (Qt 6) |
| pytest | Test suite |
| SQLite | Local database for saving results |
| requests | HTTP calls to web services |
| pandas | CSV export (with a standard-library fallback) |
| PyCharm | IDE for development |
| uv | Package and project management |

## External services used

| Service | Used for |
|---|---|
| [Photon](https://photon.komoot.io/) | Primary place-name search |
| [Nominatim](https://nominatim.openstreetmap.org/) | Place-name search fallback |
| [OpenStreetMap Routing](https://routing.openstreetmap.de/) | Preferred cycling-route service |
| [OSRM public demo server](https://router.project-osrm.org/) | Cycling-route fallback |
| [Open-Meteo](https://open-meteo.com/) | Elevation and wind data |
| [OpenTopoData](https://www.opentopodata.org/) | Backup elevation data |
| [OpenStreetMap](https://www.openstreetmap.org/) | Road network and place names |

## Project structure

```
Cyclo-route/
├── src/cycloroute/  Installable application package
│   ├── main.py      Starts the app, sets up logging and database
│   ├── gui.py       PySide6 window with 3 tabs
│   ├── analysis.py  Builds chunks and runs the analysis pipeline
│   ├── ranking.py   Scores and explains route alternatives
│   ├── physics.py   Force and geometry calculations (pure math, no I/O)
│   └── ...          API, database, paths, security, config, and model modules
├── main.py          Compatibility launcher (`uv run main.py`)
├── tests/           Offline test suite
└── docs/            Development and security notes
```

## Limitations

- **Constant speed** — the rider's speed is fixed; acceleration, braking, and traffic are not modelled
- **Downhill is free** — coasting downhill costs zero energy in the model (braking losses ignored)
- **Fixed aerodynamic values** — Cd, frontal area, and air density are constants
- **Wind is current only** — uses current wind, not a forecast for a later departure time
- **No map view** — results are shown as numbers, a graph, and a table
- **No real-world validation** — the model hasn't been compared with actual power meter data

## Local data

On first launch, the application creates per-user data, cache, and log locations:

- **Linux and other POSIX systems:** database under `~/.local/share/cycloroute/`, route cache under `~/.cache/cycloroute/`, and log under `~/.local/state/cycloroute/`. Absolute `XDG_DATA_HOME`, `XDG_CACHE_HOME`, and `XDG_STATE_HOME` values override the corresponding base directories.
- **macOS:** `~/Library/Application Support/CycloRoute/`, `~/Library/Caches/CycloRoute/`, and `~/Library/Logs/CycloRoute/`.
- **Windows:** `%APPDATA%/CycloRoute/` for data and `%LOCALAPPDATA%/CycloRoute/Cache/` and `%LOCALAPPDATA%/CycloRoute/Logs/` for cache and logs.

On POSIX systems, it restricts application directories to owner-only access (`0700`) and regular files to owner-only access (`0600`). It refuses symlinks and, on POSIX systems, files not owned by the current user. If the old `data/` checkout contains an eligible `cycloroute.db`, the application copies it to the new location without replacing files already there. All saved data — history, local reports, and the route cache (`route_cache.db`) — is stored in SQLite databases. Route analysis requires an internet connection.

Every online service CycloRoute uses is free, needs no API key, and runs on open-source software:

| Service | Open-source project | Licence |
|---|---|---|
| Photon | komoot/photon | Apache-2.0 |
| Nominatim | osm-search/Nominatim | GPL-2.0 |
| OpenStreetMap Routing (FOSSGIS) and OSRM demo | Project-OSRM/osrm-backend | BSD-2-Clause |
| Open-Meteo (elevation and wind) | open-meteo/open-meteo | AGPL-3.0 |
| OpenTopoData | ajnisbet/opentopodata | MIT |

The public servers are free for fair, non-heavy use under each provider's usage policy; Open-Meteo's free API is for non-commercial use, and every service can be self-hosted from its open-source code if needed.

## References

1. NCERT Physics Class 11 — Chapters on Laws of Motion, Work Energy and Power
2. Wilson, D. G. — *Bicycling Science*, 3rd ed., MIT Press
3. Open-Meteo.com Weather API — https://open-meteo.com
4. OpenStreetMap — https://www.openstreetmap.org
5. Python Documentation — https://docs.python.org/3/
6. PySide6 Documentation — https://doc.qt.io/qtforpython-6/

---

<div align="center">

<sub>Weather data by <a href="https://open-meteo.com/">Open-Meteo.com</a> · Map data © OpenStreetMap contributors (ODbL)</sub>

<p><a href="#top">↑ Back to top</a></p>

</div>