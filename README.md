# CycloRoute

CycloRoute is a desktop application that analyses cycling routes with real physics
(gradient, rolling resistance, aerodynamic drag), current wind data, and local
knowledge reported by users (for example a waterlogged road). Built with Python,
SQLite and PySide6.

Built as a 10-day mentored learning project, with the goal of understanding every line.

## Features

- **Physics engine** (`physics.py`): gravitational resistance, rolling resistance for 10
  surface types, and aerodynamic drag using the wind component along the direction of travel.
- **Route analysis** (`analysis.py`): place names are geocoded, a bicycle route is fetched,
  elevations are added, and the route is cut into about 500 m chunks. Each chunk gets its
  own gradient, bearing, wind, forces, power and time.
- **Live wind**: one Open-Meteo request returns the current wind for one point every 5 km
  (weather models are coarser than that); each chunk uses the wind of its 5 km block.
- **Local reports**: users record that a place has a different surface (for example "mud,
  flooded after rain"). Chunks within 300 m of an active report use that surface. Resolved
  reports are kept (`is_active = 0`), never deleted.
- **Data logger**: every analysis stores one row per chunk (inputs and outputs) in
  `segment_logs`, building a dataset for future predictive work.
- **Typo-tolerant place search** (Photon geocoder) with a dropdown of candidates.
- **Responsive GUI**: network calls run on a background `QThread`, so the window never freezes.

## How an analysis works

```
place names ─► geocode (Photon) ─► route (OSRM, bicycle) ─► thin to every 3rd point
      ─► choose chunk boundaries (~500 m) ─► elevation at the boundary points only
         (Open-Meteo, falls back to OpenTopoData if refused)
      ─► chunks (gradient, bearing, length) ─► apply local reports (surface per chunk)
      ─► wind every 5 km (Open-Meteo) ─► physics per chunk
      ─► log to SQLite ─► summary + table in the GUI
```

Route and elevation results are cached in `data/route_cache.json` (one route, keyed by place
names and coordinates), so re-running the same trip makes no elevation calls at all.

### Staying inside the free API limits

Open-Meteo's free tier allows 600 calls a minute, 5,000 an hour and 10,000 a day, and **every
coordinate in a request counts as one call**. A chunk's gradient needs the height at only its
two ends, so elevation is requested at the chunk boundaries only (about 1 point per 500 m,
instead of every route point), and wind once per 5 km instead of once per chunk. A 40 km route
now costs roughly 90 calls instead of roughly 340.

If Open-Meteo still answers HTTP 429, the whole elevation lookup is repeated with OpenTopoData
(SRTM 90 m; limit counted in requests: 1 per second, 1,000 per day, 100 points each).
Providers are never mixed inside one route, because two data sets differ by a few metres and
that would distort the gradient where they meet. If every provider refuses, the GUI shows each
provider's own explanation (for example "Hourly API request limit exceeded").

### Physics

For each chunk, with rider+bike mass `m`, gradient angle `θ = atan(gradient / 100)`:

| Force | Formula |
|-------|---------|
| Gravity | `m · g · sin θ` (negative downhill) |
| Rolling | `Crr · m · g · cos θ` (Crr depends on the surface) |
| Aerodynamic | `½ · ρ · Cd · A · v_rel²` with `v_rel = v_bike − wind·cos φ` |

`φ` is the angle between the direction of travel and the direction the wind is blowing
**towards**. Weather APIs report where wind comes **from**, so it is flipped by 180° first.
Pedalling force is `max(total, 0)` (coasting downhill costs no energy; braking is ignored);
energy = force × length; power = energy / time; time = length / speed.

## Project structure

```
Cycloroute/
├── main.py         starts the app, creates the database tables, shows the window
├── gui.py          PySide6 window: Analysis tab, Local reports tab, background Worker
├── analysis.py     builds chunks and runs the whole pipeline (analyse_route)
├── physics.py      force and geometry calculations, no I/O
├── api_handler.py  all network calls (wind, geocoding, routing, elevation); ApiError
├── database.py     all SQLite reads and writes
├── tests/          offline unit tests (physics, pipeline, database, GUI)
├── data/           cycloroute.db and route_cache.json are created here at runtime
└── pyproject.toml, uv.lock
```

Dependency direction: `main` → `gui` → `analysis` → (`physics`, `api_handler`, `database`).
Lower modules never import higher ones, and importing a module has no side effects.

## Database

`data/cycloroute.db` (SQLite). Tables used by the app today:

- **`local_reports`**: `id, label, lat, lon, surface, note, reported_at, is_active`
- **`routes`**: `id, name, start_point, end_point` (one row per analysis run)
- **`segment_logs`**: `id, route_id, chunk_index, length, gradient, surface, wind_speed,
  wind_direction, rider_mass, v_bike, force_gravity, force_rolling, force_aero, power,
  time_s, logged_at` (all chunks of one run share the same `logged_at`)

Tables from the original Day 1 design, kept with their insert/read functions but not written
by the current GUI flow (`local_reports` replaced `local_knowledge`, and chunk results go to
`segment_logs`): `segments`, `conditions`, `local_knowledge`.

All queries use `?` placeholders (never string formatting) to prevent SQL injection.

## Setup

Needs Python 3.13+ and [uv](https://docs.astral.sh/uv/).

```bash
# install uv (any distro)
curl -LsSf https://astral.sh/uv/install.sh | sh

cd Cycloroute
uv sync            # creates .venv and installs PySide6, requests, numpy, pandas
uv run main.py     # start the app
```

Qt needs one system library on some distros:

```bash
# Ubuntu / Debian
sudo apt install libxcb-cursor0
# Fedora
sudo dnf install xcb-util-cursor
```

In PyCharm: open the folder, then Settings → Python Interpreter → Existing → `.venv/bin/python`.
In DataGrip: add an SQLite data source pointing at `data/cycloroute.db` (after the first run).

## Using the app

1. **Analysis tab**: type a start place, press Enter, pick it from the dropdown. Do the same
   for the destination. Choose the default surface, rider mass and speed, then **Analyse route**.
2. Read distance, energy and time at the top, and the per-chunk table below. If local reports
   changed any chunks, a note says how many.
3. **Local reports tab**: search a place, choose its surface, add a note, **Add report**.
   Select a report and press **Resolve / reactivate** when the problem is gone or returns.

## Tests

```bash
uv run python -m unittest discover -s tests -t .
```

40 tests run offline (network calls are mocked, a temporary database is used, the GUI runs headless).

## Limitations and future work

- **Wind is the current value** at the moment of the analysis. A trip planned for a later
  departure would need the Open-Meteo hourly forecast for that time.
- **Surface is chosen by the user** (default for the whole route) and refined only by local
  reports. OSRM and the geocoder do not supply surface data; OpenStreetMap surface tags
  could be queried in future.
- **Elevation resolution is about 90 m**, so small chunks would be noisy; that is why the
  route is cut into about 500 m chunks.
- **Public free APIs** (OSRM demo, Open-Meteo, OpenTopoData, Photon) can rate-limit or be
  unavailable. Errors are reported in the GUI, caching avoids repeat calls, and elevation
  fails over to a second provider. Self-hosting OSRM and OpenTopoData would remove the limits.
- **Wind is sampled every 5 km**, so wind that changes sharply within a block is smoothed out.
- Comparison of alternative routes was left out on purpose to keep the scope achievable.
- Predictive modelling on `segment_logs` is the natural next step; the physics model stays
  the deterministic core.
- No map view yet. A map widget with the route coloured by gradient or power would be the
  main visual improvement.

## Troubleshooting

- *"Could not load the Qt platform plugin xcb"*: install the library listed under Setup.
- *"Elevation lookup failed ... 429"*: both providers are limiting you. The message names which
  limit (minute, hour or day). Wait for it to reset, or re-run a route that is already cached.
- *"Route lookup failed"*: the public OSRM server may be busy, or the two places are not
  connected by road.
