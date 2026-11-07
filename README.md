<a id="top"></a>

<div align="center">

# 🚴 CycloRoute

### Physics-based cycling route analyser

*How hard is the ride, really? Gradient · surface · wind · local knowledge*

<br>

![Python](https://img.shields.io/badge/Python-3.13%2B-3776AB?logo=python&logoColor=white&style=for-the-badge)
![PySide6](https://img.shields.io/badge/GUI-PySide6%20%2F%20Qt%206-41CD52?logo=qt&logoColor=white&style=for-the-badge)
![SQLite](https://img.shields.io/badge/Database-SQLite-003B57?logo=sqlite&logoColor=white&style=for-the-badge)
![uv](https://img.shields.io/badge/Environment-uv-DE5FE9?style=for-the-badge)
![Tests](https://img.shields.io/badge/Tests-62%20passing-2EA44F?style=for-the-badge)

![Oracle Linux](https://img.shields.io/badge/Oracle%20Linux%2010.2-primary%20platform-F80000?logo=oracle&logoColor=white&style=flat-square)
![Debian](https://img.shields.io/badge/Debian%20%2F%20Ubuntu-commands%20provided-A81D33?logo=debian&logoColor=white&style=flat-square)
![Fedora](https://img.shields.io/badge/Fedora-commands%20provided-51A2DA?logo=fedora&logoColor=white&style=flat-square)

<br>

<img src="docs/screenshot.png" alt="CycloRoute Analyse tab: summary tiles, elevation profile and a per-chunk table" width="880">

<sub>The Analyse tab after analysing a route from Chennai to Chengalpattu: summary tiles, elevation profile and the per-chunk table.</sub>

<br>

[**Quick start**](#quick-start) · [**Objective**](#s1) · [**Problem**](#s2) · [**Solution**](#s3) · [**Limitations**](#s4) · [**Software**](#s5) · [**Concepts**](#s6) · [**Bibliography**](#s8) · [**Replicate it**](#s9)

</div>

<br>

## ✨ At a glance

| | |
|---|---|
| 🎯 **What it answers** | How much *energy* and *time* a cycling route costs, not only how long it is |
| 🧩 **How** | The route is cut into ≈ 500 m chunks; gravity, rolling resistance and wind-adjusted air drag are computed for each |
| 📌 **Local knowledge** | Riders can flag a place (for example "waterlogged"); chunks near it switch to a worse surface and a lower speed |
| 🗃️ **Data** | Every run is logged to SQLite, one row per chunk, as a dataset for future predictive work; export to CSV in one click |
| 🖥️ **Interface** | PySide6 desktop app with Analyse, Local knowledge and History tabs; slow network calls run on a background thread, so the window never freezes |
| 🌐 **API budget** | ≈ 90 web calls for a 40 km route (a naive version needed ≈ 340) |
| ✅ **Quality** | 62 offline tests (pytest): the network is mocked and a temporary database is used |

<br>

## 📋 Project synopsis

| | |
|---|---|
| **Project type** | Desktop application: Python · SQLite · PySide6 |
| **Author** | *[your name]* |
| **Guide / supervisor** | *[name of your senior or guide]* |
| **Institution / course** | *[institution, department, course]* |
| **Submission** | *[month and year]* |
| **Developed on** | Oracle Linux Server 10.2 (UEK kernel 6.12, GNOME 47 on Wayland) |
| **Setup commands provided for** | Oracle Linux 10 · Debian-based · Fedora-based (see [Section 9](#s9)) |
| **AI assistance** | ChatGPT Codex 5.6 Terra (initial planning), Claude Sonnet 5.5 (development), Claude Fable 5.1 & JetBrains Junie via JetBrains AIR (final polishing) |

> [!IMPORTANT]
> The program was **developed on Oracle Linux 10.2 only**. Section 9 also gives setup
> commands for **Debian-based** and **Fedora-based** systems. Those follow each distribution's own
> package names but were **not tested by the author**. Package names differ between distributions,
> so read the warning at the start of Section 9 before copying any command.

<br>

<a id="quick-start"></a>

## 🚀 Quick start (Oracle Linux 10)

> [!WARNING]
> **These commands are for Oracle Linux 10.2 only.** Package names and package managers differ
> between Linux distributions. If you are on Debian, Ubuntu, Fedora or another distribution,
> follow the distribution-specific instructions in [Section 9](#s9) instead.

```bash
sudo dnf install git unzip xcb-util-cursor            # OS packages (Step 1 explains each)
curl -LsSf https://astral.sh/uv/install.sh | sh       # install uv, then open a NEW terminal
cd ~/PycharmProjects/Cycloroute                       # the project folder (capital C)
uv sync --locked                                      # create .venv with the exact locked versions
uv run pytest                                         # 62 tests, all should pass
uv run main.py                                        # start the application
```

The first analysis of a new route needs internet access. Full instructions for Oracle Linux, Debian-based
and Fedora-based systems, plus troubleshooting, are in [Section 9](#s9).

<br>

## 📑 Table of contents

1. [Objective](#s1)
2. [Problem statement](#s2)
3. [Proposed solution](#s3)
4. [Limitations and future work](#s4)
5. [Software used](#s5)
6. [Physics, mathematics and engineering concepts](#s6)
7. [Project structure and database](#s7)
8. [Bibliography](#s8)
9. [Where this project was created and how to replicate it](#s9)

---

<a id="s1"></a>

## 1 · 🎯 Objective

The objective of CycloRoute is to build a desktop application that estimates **how hard a cycling
route really is**, rather than only how long it is. For a route between two places entered by the
user, the application must:

1. **Fetch** a cycling route and cut it into short segments of about 500 m.
2. **Compute**, for every segment, the three resistive forces a cyclist works against (gravity on
   slopes, rolling resistance of the surface, aerodynamic drag including the effect of wind), and
   from them the power, time and energy needed.
3. **Use local knowledge** supplied by users (for example "this road is waterlogged after rain") to
   change the assumed surface and speed of the affected segments.
4. **Store** every analysis in a local SQLite database, so that a dataset for future predictive work
   is built up over time.
5. **Present** everything in a clean graphical interface.

A second, equally important objective was educational: the project was built over a fixed 10-day plan
with the rule that every line of code must be understood and explainable. This shaped the design
towards small modules with one job each.

<p align="right"><a href="#top">⬆ back to top</a></p>

---

<a id="s2"></a>

## 2 · ❓ Problem statement

General-purpose map applications report distance and travel time. For a cyclist, these two numbers
hide most of what matters:

| Factor | Why it matters |
|---|---|
| ⛰️ **Terrain** | A flat 60 km and a rolling 60 km take very different amounts of energy. Gradient changes the gravitational force directly. |
| 🛣️ **Surface** | Rolling resistance on mud or sand is several times that on asphalt. |
| 💨 **Wind** | Air drag grows with the *square* of the speed relative to the air, so a headwind costs far more than a tailwind saves. |
| 📍 **Local conditions** | Flooded sections after rain, broken roads and similar facts are known to local riders but absent from map data. |

No single free tool combines these factors per segment of a chosen route, lets local riders correct
the surface, and keeps the results as structured data. CycloRoute addresses this gap.

<p align="right"><a href="#top">⬆ back to top</a></p>

---

<a id="s3"></a>

## 3 · 💡 Proposed solution

CycloRoute is a modular Python application. Each module has one job, and dependencies point in one
direction only: the interface depends on analysis, analysis depends on physics, API access and the
database, never the reverse.

### 3.1 Architecture

```mermaid
flowchart TD
    main["main.py<br/>start-up"] --> gui["gui.py<br/>windows, tabs, worker thread"]
    main --> database
    gui --> analysis["analysis.py<br/>chunks and pipeline"]
    gui --> api
    gui --> database
    gui --> physics
    analysis --> physics["physics.py<br/>forces and geometry<br/>(no input/output)"]
    analysis --> api["api_handler.py<br/>all network calls"]
    analysis --> database["database.py<br/>all SQLite access"]
```

### 3.2 Processing pipeline

```mermaid
flowchart LR
    A["📍 Place names"] --> B["Place search<br/>Photon, then<br/>Nominatim"]
    B --> C["Route<br/>bicycle server,<br/>OSRM fallback"]
    C --> D["Thin to<br/>every 3rd point"]
    D --> E["Chunk boundaries<br/>about 500 m"]
    E --> F["Elevation at boundaries<br/>Open-Meteo, then<br/>OpenTopoData"]
    F --> G["Chunks<br/>length, bearing,<br/>gradient"]
    G --> H["Local knowledge<br/>surface and speed<br/>per chunk"]
    H --> I["Wind every 5 km<br/>Open-Meteo"]
    I --> J["Physics per chunk<br/>forces, time,<br/>energy, power"]
    J --> K[("SQLite log")]
    J --> L["🖥 Summary<br/>and table"]
```

<details>
<summary>Plain-text version of the pipeline (for viewers that do not draw diagrams)</summary>

```
place names ─► search (Photon, Nominatim as backup) ─► route (FOSSGIS bicycle server, OSRM demo as backup)
      ─► thin to every 3rd point ─► choose chunk boundaries (~500 m)
      ─► elevation at the boundary points only
         (Open-Meteo, automatic fail-over to OpenTopoData)
      ─► chunks: length, bearing, gradient (clamped to ±20 %)
      ─► wind every 5 km (Open-Meteo; calm wind and a warning if it fails)
      ─► apply active local knowledge (surface and speed per chunk)
      ─► forces, time, energy and power per chunk
      ─► log all chunks to SQLite ─► summary tiles, elevation profile and per-chunk table in the GUI
```

</details>

### 3.3 Main features

| Feature | What it does |
|---|---|
| ⚙️ **Physics engine** (`physics.py`) | Gravitational resistance, rolling resistance (10 surfaces to choose from, plus two used by local reports), aerodynamic drag using the wind component along the direction of travel, great-circle distance and compass bearing. No input/output, so it is fully testable. |
| 🧮 **Route analysis** (`analysis.py`) | Builds chunks, merges the physics with wind data, applies local knowledge, saves the results and returns everything the interface shows. If the weather service fails it continues with calm wind and a warning; a database failure never loses the results. |
| 📌 **Local knowledge** | A user records a place, a problem type (waterlogged, potholes, loose gravel, roadworks), a radius and a note. Chunks within the radius get a worse surface (never a better one) and a lower speed. Resolved reports are kept (`is_active = 0`), never deleted, so history is preserved. |
| 🗃️ **Data logger** | Each run stores one row per chunk (inputs and outputs) in `segment_logs`. All rows of one run share the same timestamp. The History tab summarises the runs and exports the table to CSV. |
| 🖥️ **Responsive GUI** (`gui.py`) | Three tabs (Analyse, Local knowledge, History), an elevation profile and a shortcut to report a problem on a selected chunk. Place search and analysis run on a background `QThread`, so the window never freezes. Every failure (no internet, rate limit, place not found) gets its own plain-language message. |
| 📉 **API budget control** | Elevation only at chunk boundaries, wind once per 5 km, route caching, short retries on busy answers, and elevation fail-over to a second provider (see 3.4). |
| ✅ **Test suite** | 62 offline `pytest` tests (physics, database, analysis, API failures, headless GUI). The network is mocked and a temporary database is used. |

### 3.4 Design decision worth explaining: the API call budget

The free Open-Meteo service allows 600 calls per minute, 5,000 per hour and 10,000 per day, and counts
**every coordinate in a request as one call**. The first version sent every route point for elevation
and every chunk for wind, about 340 calls for a 40 km route, which triggered HTTP 429 (too many
requests). The fix has four parts:

1. A chunk's gradient needs only the heights at its two ends, so elevation is requested **at chunk
   boundaries only**.
2. Weather models are coarse, so wind is sampled **once per 5 km** block. The total drops to roughly
   90 calls for the same route.
3. If Open-Meteo still refuses, the **whole** route is re-requested from OpenTopoData (whose limit
   counts requests, not points). Providers are **never mixed inside one route**, because two
   elevation datasets differ by a few metres, which would distort the gradient where they meet.
4. Public servers sometimes answer "busy" (HTTP 429, 502, 503 or 504). Each request is retried twice, after
   2 s and 4 s, before an error is shown. Elevation requests are sent in batches of 100 points, the
   maximum both providers accept. The route needs about 3 web requests in total; the budget above counts
   coordinates, because that is how Open-Meteo counts.

<p align="right"><a href="#top">⬆ back to top</a></p>

---

<a id="s4"></a>

## 4 · ⚠️ Limitations and future work

### Modelling limitations

- **Constant speed.** The rider's speed is one fixed input (in km/h in the interface). The only change is
  that a local-knowledge report slows the affected chunks to a fraction of that speed. Acceleration, braking,
  junctions, traffic lights and rest stops are not modelled.
- **Steep ramps are under-estimated.** The gradient of every chunk is limited to ±20 %.
- **Downhill is free coasting.** Pedal force is `max(total force, 0)`: a downhill chunk costs zero
  energy, and braking losses and a maximum safe speed are ignored.
- **Mechanical work only.** Results are work done against resistive forces. Drivetrain efficiency and
  the rider's metabolic (food) energy are not included.
- **Fixed aerodynamic parameters.** `Cd = 0.9`, frontal area `A = 0.4 m²` and air density
  `ρ = 1.225 kg/m³` (sea-level standard atmosphere) are constants. Drafting, rider position, altitude
  and temperature are not modelled.
- **Approximate rolling-resistance values.** The surface coefficients are textbook-style estimates;
  in reality they depend on tyre, pressure and surface condition. They have not been calibrated.
- **No validation against real rides.** The model has not been compared with measured power-meter
  data, so absolute numbers are estimates. Relative comparisons (headwind against tailwind, flat
  against hilly) are the reliable output.

### Data limitations

- **Wind is a snapshot.** It uses the *current* value at the moment of analysis, not the forecast for
  a later departure time. It is sampled every 5 km, uses the 10 m wind height, and ignores gusts and
  shelter from buildings and trees.
- **Elevation resolution is about 90 m**, so short steep ramps, bridges and underpasses are smoothed. A
  leftover shorter than 250 m at the end of a route is merged into the previous chunk. Gradients are
  clamped to ±20 %, because elevation noise over a short chunk could otherwise produce impossible slopes.
- **Surface is not known from the map data.** The whole route uses one user-chosen surface, refined
  only by local reports.
- **Local reports are simple.** A report affects a chunk if the chunk's midpoint lies within the report's
  radius plus half the chunk length. Each problem type has a fixed surface and speed factor (waterlogged 0.6,
  potholes 0.75, loose gravel 0.8, roadworks 0.5) chosen as reasonable estimates, not measured. Reports are
  not moderated or verified, and they live in one local database (no sharing between users).
- **Only one route is analysed.** Comparison of alternative routes (planned for Day 5) was left out
  deliberately to keep the scope achievable.

> [!WARNING]
> **Routing profile must be verified.** The application first asks the FOSSGIS routing server, which runs
> OSRM with a bicycle profile, and falls back to the OSRM public demo server only if the first one fails or
> finds no route (the fallback is written to `logs/cycloroute.log`). The demo server's profile support has
> changed over time, and older documentation says it served only car routing, so a route that came from the
> fallback may be a car route. Check the first server yourself with this command, which prints the route
> distance from the bicycle server and from the demo server's car data (the word `driving` in the first
> address is only a placeholder; that server picks its profile from `routed-bike` in the path):
>
> ```bash
> for u in https://routing.openstreetmap.de/routed-bike/route/v1/driving https://router.project-osrm.org/route/v1/driving; do curl -s "$u/80.2707,13.0827;79.9757,12.6819?overview=false" | grep -o '"distance":[0-9.]*' | head -1; done
> ```
>
> A cycling route normally differs from the car route. If both numbers are identical, treat the routing as
> car-like and use, or self-host, a server with a real bicycle profile.

### Service and licence limitations

- **Free public services can limit or fail.** The FOSSGIS routing server, the OSRM demo, Open-Meteo, OpenTopoData, Photon and
  Nominatim have rate limits, no uptime guarantee and non-commercial terms. Errors are reported
  clearly and results are cached, but a self-hosted stack would remove the dependency.
- **Attribution.** Open-Meteo data is licensed CC BY 4.0 and OpenStreetMap data under ODbL; both ask
  for visible credit. The GUI does not display these credits yet.

### Software limitations

- No map view (results are summary tiles, an elevation profile and a table), English interface only, no
  installer (the project is run with `uv`).
- Developed on **Oracle Linux 10.2**. The Debian-based and Fedora-based commands are untested by the author,
  and Windows and macOS were not tried.
- The `segments` and `conditions` tables from the original Day 1 design remain in the schema with working
  functions (covered by tests), but the analysis writes only to `routes` and `segment_logs`, which already hold
  the same per-chunk inputs, including the wind snapshot.
- `numpy` is a declared dependency from the original plan but is **not imported**. `pandas` is imported only
  by the CSV export (`database.export_logs_csv`). All numerical work uses Python's `math` module.

### Future work

Wind forecast for the departure time · surface data from OpenStreetMap tags · a saved "home" location for
place search (today results are biased towards the start of your last analysis) · a map widget with the route
coloured by gradient or power · an acceleration and braking model · calibration against power-meter data · a
predictive model trained on `segment_logs` · shared local reports · packaging as an installable application.

<p align="right"><a href="#top">⬆ back to top</a></p>

---

<a id="s5"></a>

## 5 · 🧰 Software used

### 5.1 Development tools

| Tool | Role in this project |
|---|---|
| 🐧 **Oracle Linux Server 10.2** (GNOME 47, Wayland, UEK kernel 6.12) | Operating system the project was developed and run on. A RHEL-compatible distribution that uses `dnf`. |
| ⚡ **uv** (Astral) | Project and package manager: creates the `.venv`, installs exact versions from `uv.lock`, runs the program (`uv sync`, `uv run`). Chosen over `virtualenv` and Poetry because it needs fewer concepts. |
| 🧩 **JetBrains Toolbox App** | Installs and updates the JetBrains IDEs below. |
| 🐍 **PyCharm** (JetBrains) | Main editor for the Python code: debugging, running tests, interpreter management. |
| 🗄️ **DataGrip** (JetBrains) | Inspecting and querying the SQLite database `data/cycloroute.db` with SQL. |
| 🌿 **Git** | Version control. The database and the cache are excluded through `.gitignore`. |
| 🔤 **Python 3.14** | Programming language. Managed by `uv`; the project requires 3.13 or newer. |

### 5.2 AI assistance

This project used AI tools at different stages of development. The code was reviewed and understood by the
author at every step.

| Stage | Tool | What it did |
|---|---|---|
| **Initial planning** | ChatGPT Codex 5.6 Terra | Helped define the project scope, module boundaries, and the 10-day plan. |
| **Development** | Claude Sonnet 5.5 | Used interactively to write and debug code, explain physics formulas, and design the database schema. |
| **Final polishing** | Claude Fable 5.1 & JetBrains Junie via JetBrains AIR | Code quality improvements, robustness fixes, test additions, and documentation. |

> [!NOTE]
> **JetBrains AIR** (Artificial Intelligence Assistant for Developers) is the JetBrains AI coding assistant
> integrated into PyCharm. JetBrains Junie is the autonomous programming agent that runs inside AIR,
> handling multi-step tasks like refactoring, testing, and documentation updates.

### 5.3 Python packages (versions pinned in `uv.lock`)

**Direct dependencies**, declared in `pyproject.toml`:

| Package | Version | Purpose | Imported by the code? |
|---|---|---|---|
| `PySide6` | 6.12.0 | Qt 6 bindings: windows, tabs, tables, threads, signals | ✅ Yes (`gui.py`, `main.py`) |
| `requests` | 2.34.2 | HTTP client for all web services | ✅ Yes (`api_handler.py`) |
| `numpy` | 2.5.4 | Numerical arrays (planned for vector mathematics) | ❌ **No**, declared only |
| `pandas` | 3.0.6 | Tabular data: reads `segment_logs` and writes the CSV export | ✅ Yes (`database.py`, CSV export only) |
| `pytest` | development dependency, version in `uv.lock` | Test runner: fixtures, `monkeypatch`, temporary folders | ✅ Yes (`tests/`, `conftest.py`) |

**Installed automatically** as dependencies of the packages above:

| Package | Version | Needed by / purpose |
|---|---|---|
| `shiboken6` | 6.12.0 | PySide6: binds C++ Qt classes to Python |
| `pyside6-essentials` | 6.12.0 | PySide6: core Qt modules (Core, Gui, Widgets) |
| `pyside6-addons` | 6.12.0 | PySide6: additional Qt modules |
| `pyside6-pdf` | 6.12.0.140 | Part of the PySide6 installation, unused here |
| `pyside6-webengine` | 6.12.0.140 | Part of the PySide6 installation, unused here |
| `urllib3` | 2.8.0 | `requests`: low-level HTTP connections |
| `certifi` | 2026.7.22 | `requests`: trusted HTTPS certificate authorities |
| `charset-normalizer` | 3.5.2 | `requests`: detects the text encoding of responses |
| `idna` | 3.20 | `requests`: international domain names |
| `python-dateutil` | 2.9.0.post0 | `pandas`: date handling |
| `six` | 1.17.0 | `python-dateutil`: Python 2/3 compatibility helpers |
| `tzdata` | 2026.5 | `pandas`: time-zone database |
| `pluggy`, `iniconfig`, `packaging`, `pygments` | see `uv.lock` | `pytest`: plugin system, config parsing, version handling, readable output |

**Python standard library modules used:** `sqlite3` (database), `math` (trigonometry and physics
formulas), `json` (route cache), `pathlib` (file paths), `time` (pauses and retries between API calls),
`datetime` (timestamps), `contextlib` (the database connection context manager), `logging` (log file) and
`sys` (application start). The tests use `pytest`.

### 5.4 External web services and data

| Service | Used for | Notes |
|---|---|---|
| 🔎 **Photon** (Komoot) | Typo-tolerant place search (first choice) | Returns candidates for a dropdown |
| 🔎 **Nominatim** (OpenStreetMap) | Exact place search, used when Photon finds nothing or fails | Needs a User-Agent and about 1 request per second |
| 🧭 **FOSSGIS OSRM** (bicycle) | Cycling route geometry (GeoJSON), first choice | Public server hosted by FOSSGIS e.V.; see the warning in Section 4 |
| 🧭 **OSRM** public demo server | Fallback router if the first server fails | Profile support has changed over time; see the warning in Section 4 |
| 🌬️ **Open-Meteo** forecast API | Current wind speed and direction (m/s) | Free tier, non-commercial, CC BY 4.0 |
| ⛰️ **Open-Meteo** elevation API | Elevation (first provider) | Counts each coordinate as one call |
| ⛰️ **OpenTopoData** (SRTM 90 m) | Elevation fail-over provider | 100 points per request, 1 request per second, 1,000 per day |
| 🗺️ **OpenStreetMap** data | Road network and place names | © OpenStreetMap contributors, ODbL |

<p align="right"><a href="#top">⬆ back to top</a></p>

---

<a id="s6"></a>

## 6 · 🔬 Physics, mathematics and engineering concepts

### 6.1 Physics of cycling

For a rider plus bicycle of mass *m* on a road of gradient angle θ, three forces oppose motion:

| Force | Formula | Meaning |
|---|---|---|
| ⛰️ Gravitational resistance | *F*<sub>g</sub> = *m g* sin θ | Component of weight along the slope. Positive uphill, negative downhill. |
| 🛞 Rolling resistance | *F*<sub>r</sub> = *C*<sub>rr</sub> *m g* cos θ | Tyre and surface friction. *C*<sub>rr</sub> depends on the surface (asphalt 0.004 up to sand 0.030). |
| 💨 Aerodynamic drag | *F*<sub>a</sub> = ½ ρ *C*<sub>d</sub> *A* *v*<sub>rel</sub>² | Air resistance, with ρ = 1.225 kg/m³, *C*<sub>d</sub> = 0.9, *A* = 0.4 m². |

with *g* = 9.81 m/s² and θ = arctan(gradient % / 100).

**Per-chunk model.** For every chunk of length *L* at constant speed *v*:

```
F_pedal = max(F_g + F_r + F_a, 0)      downhill chunks coast, they never give energy back
time    = L / v
energy  = F_pedal × L                  joules  (J = N·m)
power   = energy / time                watts   (W = J/s)
```

The route totals are the sums of distance, time and energy over all chunks.

| Concept | How it is used |
|---|---|
| **Newton's laws, force balance** | At constant speed the rider's pedal force equals the sum of the resistive forces. |
| **Inclined plane** | Splitting weight into components along and perpendicular to the slope gives the sin θ and cos θ terms. |
| **Rolling resistance coefficient** | A dimensionless ratio of rolling force to normal force. |
| **Quadratic aerodynamic drag** | Drag grows with the square of the speed *relative to the air*. A headwind raises the cost sharply; a tailwind lowers it by less than the same speed change would suggest. |
| **Relative velocity** | *v*<sub>rel</sub> = *v*<sub>bike</sub> − *v*<sub>wind along travel</sub>. |
| **Reference frames for wind** | Weather services report where the wind blows **from**. It is turned by 180° to get where it blows **towards** before comparing with the direction of travel. A wrong test result (26.68 N instead of 5.51 N) exposed this mistake during development. |
| **Work, energy, power** | Energy = force × distance (*W* = *F d*); time = length / speed; power = energy / time. Unit analysis confirms them: J = N·m, W = J/s. |
| **Standard atmosphere** | The air density 1.225 kg/m³ is the sea-level value of the ISA model. |
| **Coasting assumption** | A negative total force (downhill) is clamped to zero pedalling energy. |

### 6.2 Mathematics and geometry

| Concept | How it is used |
|---|---|
| **Trigonometry in radians** | `atan`, `sin`, `cos`, `atan2`; degree–radian conversion. |
| **Vector projection (dot-product idea)** | The wind vector is projected onto the direction of travel with cos φ, where φ is the angle between them. A crosswind (φ = 90°) contributes nothing. |
| **Modular arithmetic for angles** | `(diff + 180) % 360 − 180` wraps any compass difference into −180° … 180°, so 350° and 10° are 20° apart, not 340°. |
| **Great-circle distance (haversine)** | Distance between two latitude/longitude points on a sphere of radius 6,371 km. |
| **Initial bearing (forward azimuth)** | Compass angle 0° to 360° from one point to the next. |
| **Gradient as rise over run** | Percent slope, and its conversion to an angle. |
| **Discretisation and summation** | The route is approximated by chunks of about 500 m; total energy, time and distance are sums over chunks. |
| **Resolution and sampling** | Elevation data of about 90 m resolution cannot resolve small segments, so chunks are longer than the data resolution. |
| **Coordinate conventions** | WGS84 latitude/longitude; GeoJSON stores points as [longitude, latitude], the reverse of the usual spoken order. |

### 6.3 Geospatial concepts

- **Geocoding** (place name to coordinates) with candidate lists, so the user chooses the intended place.
- **Routing on a road graph.** A routing engine (OSRM) finds the best path through the OpenStreetMap
  road network and returns its geometry.
- **Digital elevation model (DEM)** and the SRTM mission as the source of terrain heights.

### 6.4 Database concepts

- **Relational model** with primary keys, foreign keys and `NOT NULL` constraints.
- **Parameterised queries** (`?` placeholders, never string formatting) to prevent SQL injection.
- **Transactions and atomicity.** `executemany` inside one connection and one commit means a run is
  logged completely or not at all. A small context manager (`get_connection`) commits when its block
  succeeds, rolls back when it fails and always closes the connection.
- **Soft delete.** Resolved local reports are marked `is_active = 0` instead of being deleted.
- **Run grouping.** One shared timestamp per analysis run groups its rows.
- **Dataset design for machine learning.** `segment_logs` stores inputs and outputs side by side, one
  row per chunk per run.
- **Schema evolution.** `CREATE TABLE IF NOT EXISTS` does not change an existing table. Missing columns are
  added with `ALTER TABLE`; where a constraint has to be loosened (`segment_id NOT NULL`), SQLite cannot do it
  in place, so `local_knowledge` is rebuilt: rename, create, copy the rows, drop. A test starts from an
  old-format table to prove that the upgrade keeps its rows.
- **Joins and aggregation.** The History tab uses `LEFT JOIN` and `GROUP BY` with `SUM`, `COUNT` and `AVG` to
  turn chunk rows back into one summary row per run.
- **Foreign-key enforcement.** `PRAGMA foreign_keys = ON` is switched on for every connection.

### 6.5 Software engineering concepts

- **Modular design and separation of concerns**, with one job per module and a one-way dependency
  direction. Importing a module has no side effects; setup happens in `main.py`.
- **Web APIs and HTTP.** GET requests, query parameters, JSON as nested dictionaries and lists, status
  codes (200 and 429), timeouts and User-Agent headers.
- **Error handling.** `try`/`except` for network failures plus a separate status-code check, because a
  "successful" connection can still carry an error response. A family of custom exceptions (`ApiError` and
  its subclasses `NoInternetError`, `RateLimitError`, `PlaceNotFoundError`) carries a user-readable message
  from the lowest level to the dialog box, and busy answers (429, 502, 503, 504) are retried after a pause.
- **Caching** of route and elevation data to avoid repeated calls.
- **Rate limiting, call budgeting and fail-over redundancy** between two providers, with a rule
  against mixing data sources inside one route.
- **Event-driven GUI programming.** Widgets, layouts, signals and slots, and a stylesheet for appearance.
- **Concurrency.** A `QThread` worker runs slow network calls so the GUI thread stays responsive.
  Results return through signals, because widgets must only be touched from the GUI thread.
- **Automated testing.** 62 `pytest` tests with a fixture (`temp_db`) that gives every test its own empty
  database, `monkeypatch` to replace the network and file paths, and headless (offscreen) GUI tests that run
  the real window with the analysis replaced by a fake.
- **Graceful degradation.** If the weather service fails, the analysis continues with calm wind and a visible
  warning; if saving to the database fails, the results are still shown.
- **Logging.** The `logging` module writes to the console and to `logs/cycloroute.log`. Unexpected errors are
  logged with their traceback and shown to the user as a short message.
- **Reproducible environments.** A virtual environment and a lock file (`uv.lock`) pin every package version.
- **Version control.** Generated data (database, cache) is kept out of Git.

<p align="right"><a href="#top">⬆ back to top</a></p>

---

<a id="s7"></a>

## 7 · 🗂️ Project structure and database

```
Cycloroute/
├── main.py         starts the app, sets up logging, creates the database tables, shows the window
├── gui.py          PySide6 window: Analyse, Local knowledge and History tabs, elevation profile, background TaskThread
├── analysis.py     builds chunks, applies local knowledge and runs the whole pipeline (analyse_route)
├── physics.py      force and geometry calculations, no input/output
├── api_handler.py  all network calls (place search, routing, elevation, wind) and the ApiError family
├── database.py     all SQLite reads and writes, schema creation and upgrade, CSV export
├── conftest.py     shared pytest fixture: a temporary database and route cache for every test
├── tests/          62 offline tests: physics, database, analysis, api_handler, gui
├── docs/           screenshot used in this README
├── data/           cycloroute.db and route_cache.json are created here at run time
├── logs/           cycloroute.log is created here at run time (gitignored)
└── pyproject.toml, uv.lock, README.md, config.py
```

**Database `data/cycloroute.db` (SQLite).** Tables written by the current application:

| Table | Columns |
|---|---|
| `routes` | id, name, start_point, end_point (one row per distinct trip; analysing the same trip again reuses the row) |
| `local_knowledge` | id, segment_id (optional), lat, lon, radius_m, kind, note, reported_at, is_active |
| `segment_logs` | id, route_id, chunk_index, length, gradient, surface, wind_speed, wind_direction, rider_mass, v_bike, force_gravity, force_rolling, force_aero, power, time_s, logged_at |

Tables from the original design that are kept with their functions but not written by the analysis:
`segments` and `conditions`.

**Using the application.** In the **Analyse** tab, type a start place, press Enter (or *Find*) and choose it
from the list; do the same for the destination; choose the road surface, rider mass and riding speed (km/h),
then press *Analyse route*. Distance, energy, time, average power and total climb appear as tiles, with an
elevation profile and a per-chunk table below; chunks affected by a local report are highlighted. To report a
problem, select a table row and press *Report issue on selected chunk*, or open the **Local knowledge** tab,
find a place, choose the problem type and radius, add a note and press *Save report*. Select a report and use
*Mark resolved / active again* when the problem is gone or returns. Reports apply to the next analysis. The
**History** tab lists every past run and can export the whole log to CSV.

<p align="right"><a href="#top">⬆ back to top</a></p>

---

<a id="s8"></a>

## 8 · 📚 Bibliography

**Cycling physics and models**

1. Wilson, D. G. (with Papadopoulos, J.) (2004). *Bicycling Science* (3rd ed.). MIT Press.
2. Martin, J. C., Milliken, D. L., Cobb, J. E., McFadden, K. L., & Coggan, A. R. (1998). Validation of
   a mathematical model for road cycling power. *Journal of Applied Biomechanics, 14*(3), 276–291.
3. International Organization for Standardization. (1975). *ISO 2533:1975 Standard Atmosphere*. ISO.

**Mathematics and geodesy**

4. Sinnott, R. W. (1984). Virtues of the haversine. *Sky and Telescope, 68*(2), 159.
5. Veness, C. *Calculate distance, bearing and more between latitude/longitude points*. Movable Type
   Scripts. https://www.movable-type.co.uk/scripts/latlong.html
6. Strang, G. (2016). *Introduction to Linear Algebra* (5th ed.). Wellesley-Cambridge Press. (vector
   projection)

**Geospatial data and services**

7. Luxen, D., & Vetter, C. (2011). Real-time routing with OpenStreetMap data. *Proceedings of the 19th
   ACM SIGSPATIAL International Conference on Advances in Geographic Information Systems*, 513–516.
   https://doi.org/10.1145/2093973.2094062
8. Project OSRM. *Demo server* (usage policy and profiles).
   https://github.com/Project-OSRM/osrm-backend/wiki/Demo-server ; FOSSGIS e.V. *OpenStreetMap routing
   service*. https://routing.openstreetmap.de
9. Farr, T. G., et al. (2007). The Shuttle Radar Topography Mission. *Reviews of Geophysics, 45*(2),
   RG2004. https://doi.org/10.1029/2005RG000183
10. Zippenfenig, P. (2023). *Open-Meteo.com Weather API* [Computer software]. Zenodo.
    https://doi.org/10.5281/zenodo.7970649 (terms and rate limits: https://open-meteo.com/en/pricing)
11. Open Topo Data. *Public API and datasets*. https://www.opentopodata.org
12. OpenStreetMap contributors. *OpenStreetMap*, licensed under the Open Database Licence (ODbL).
    https://www.openstreetmap.org/copyright
13. Nominatim documentation. https://nominatim.org ; Photon geocoder, Komoot. https://photon.komoot.io

**Software, libraries and tools**

14. Python Software Foundation. *Python 3 documentation* (`sqlite3`, `math`, `json`, `pathlib`,
    `contextlib`, `logging`). https://docs.python.org/3/ ; Krekel, H., et al. *pytest documentation*.
    https://docs.pytest.org
15. Owens, M., & Allen, G. (2010). *The Definitive Guide to SQLite* (2nd ed.). Apress. Also: SQLite
    documentation, https://www.sqlite.org/docs.html
16. The Qt Company. *Qt for Python (PySide6) documentation*. https://doc.qt.io/qtforpython-6/ ; *Threads
    and QObjects*, https://doc.qt.io/qt-6/threads-qobject.html
17. Reitz, K., et al. *Requests: HTTP for Humans*. https://requests.readthedocs.io
18. Harris, C. R., et al. (2020). Array programming with NumPy. *Nature, 585*, 357–362.
    https://doi.org/10.1038/s41586-020-2649-2
19. McKinney, W. (2010). Data structures for statistical computing in Python. *Proceedings of the 9th
    Python in Science Conference*, 56–61. https://doi.org/10.25080/Majora-92bf1922-00a
20. Astral. *uv documentation*. https://docs.astral.sh/uv/
21. JetBrains. *PyCharm, DataGrip and Toolbox App documentation*. https://www.jetbrains.com/help/
22. Oracle Corporation. *Oracle Linux 10 documentation*. https://docs.oracle.com/en/operating-systems/oracle-linux/10/ ;
    *Oracle Linux yum server* (package and repository browser). https://yum.oracle.com
23. Debian Project and Ubuntu: package search, https://packages.debian.org and https://packages.ubuntu.com ;
    Fedora Project: package documentation, https://docs.fedoraproject.org

**Software engineering**

24. Parnas, D. L. (1972). On the criteria to be used in decomposing systems into modules.
    *Communications of the ACM, 15*(12), 1053–1058.
25. Fielding, R. T. (2000). *Architectural styles and the design of network-based software architectures*
    (Doctoral dissertation, University of California, Irvine). (REST and web APIs)

<p align="right"><a href="#top">⬆ back to top</a></p>

---

<a id="s9"></a>

## 9 · 🖥️ Where this project was created and how to replicate it

### 9.1 Where it was created

| | |
|---|---|
| **Operating system** | Oracle Linux Server 10.2 with the Unbreakable Enterprise Kernel (UEK), GNOME 47 on Wayland |
| **Editors** | PyCharm for the code and DataGrip for SQL on the database, both installed through the JetBrains Toolbox App |
| **Python environment** | A `.venv` created and managed by `uv` from `pyproject.toml` and `uv.lock` |
| **Project folder** | `~/PycharmProjects/Cycloroute` (note the capital C) |
| **Method** | A 10-day mentored plan: setup and schema, SQLite, physics, APIs, route analysis, data logger, GUI, integration, testing and polish, with every module explained line by line |

> [!WARNING]
> **Read this before copying any command.**
>
> - Only **Oracle Linux 10.2** was used to develop this project. The **Debian-based** and
>   **Fedora-based** commands below use those distributions' documented package names but have **not
>   been tested by the author**.
> - **Package names and package managers differ between distributions** (`dnf`, `apt`). Never run a
>   command written for another family. If a package is "not found" on your release, search your own
>   repositories (`dnf search`, `apt search`) instead of guessing.
> - The *Python* package versions are identical on every system, because `uv.lock` pins them. Only the
>   operating-system layer (Steps 1 and 2) differs.
> - Never run a command you do not understand with `sudo`. Each block below explains what it does.

### 9.2 Cheat sheet: the same job on three distribution families

| Job | 🔴 Oracle Linux 10 | 🟠 Debian-based (Debian, Ubuntu, Mint) | 🔵 Fedora-based |
|---|---|---|---|
| Package manager | `dnf` | `apt` | `dnf` |
| Update the system | `sudo dnf upgrade --refresh` | `sudo apt update` then `sudo apt upgrade` | `sudo dnf upgrade --refresh` |
| Git and unzip | `git unzip` | `git unzip` | `git unzip` |
| Qt window library | `xcb-util-cursor` (AppStream) | `libxcb-cursor0` | `xcb-util-cursor` |
| FUSE 2 (JetBrains Toolbox) | `fuse-libs` (BaseOS) | `libfuse2` (Ubuntu 22.04) · `libfuse2t64` (Ubuntu 24.04 and newer) | `fuse fuse-libs` |
| Install `uv` | Astral installer (`curl`) | Astral installer (`curl`) | `sudo dnf install uv` |

### Step 1 · Prepare the operating system (choose **one** of the three)

<details open>
<summary><b>🔴 Oracle Linux 10</b> (primary platform)</summary>

<br>

Oracle Linux 10 is RHEL-compatible and uses `dnf`. Its two core repositories, **BaseOS** (`ol10_baseos_latest`)
and **AppStream** (`ol10_appstream`), are enabled by default and contain every OS package used below.
First check what you have:

```bash
cat /etc/oracle-release     # expect: Oracle Linux Server release 10.x
dnf repolist                # must list ol10_baseos_latest and ol10_appstream
python3 --version           # normally 3.12: older than the 3.13 this project needs (uv solves this)
```

Then prepare the system:

```bash
# 1. Upgrade the installed packages. "--refresh" first re-downloads the repository metadata.
#    If a new UEK kernel was installed, reboot afterwards:  sudo reboot
sudo dnf upgrade --refresh

# 2. Install the OS-level packages:
#    git             version control
#    unzip           open the project archive
#    xcb-util-cursor library that the Qt X11 ("xcb") plugin inside PySide6 loads at start-up (AppStream)
#    fuse-libs       FUSE 2 library required by the JetBrains Toolbox AppImage (BaseOS)
sudo dnf install git unzip xcb-util-cursor fuse-libs

# 3. Install uv with Astral's official installer (curl is already part of Oracle Linux),
#    then open a NEW terminal so that your PATH is refreshed, and check it.
curl -LsSf https://astral.sh/uv/install.sh | sh
uv --version
```

**Why Astral's installer and not a package?** The system Python of Oracle Linux 10 is 3.12, while the
project requires 3.13 or newer. The installer-provided `uv` downloads a suitable Python by itself during
`uv sync` and keeps it inside its own folder, so the system Python is never touched. The installer puts
`uv` in `~/.local/bin`. If you prefer to read the installer first, open `https://astral.sh/uv/install.sh`
in a browser.

<details>
<summary>Alternative: install <code>uv</code> from Oracle's EPEL repository</summary>

<br>

```bash
sudo dnf install oracle-epel-release-el10      # adds Oracle's mirror of EPEL (Extra Packages for Enterprise Linux)
dnf repolist --all | grep -i epel              # note the repository id; it must say "enabled"
sudo dnf install uv
uv --version
```

If the EPEL repository is listed as *disabled*, enable it with `sudo dnf config-manager --enable <repository-id>`
(the `config-manager` command comes from the `dnf-plugins-core` package). Two cautions: the packaged `uv` is
usually older than Astral's, and, like Fedora's package, it prefers the **system Python**. If `uv sync` says no
suitable Python was found, run `uv python install 3.14` first, then repeat `uv sync --locked`. If `uv` reports
that `uv.lock` was written by a newer version, use Astral's installer instead.

</details>

</details>

<details>
<summary><b>🟠 Debian-based: Debian, Ubuntu, Linux Mint, Pop!_OS</b> (commands provided, untested)</summary>

<br>

```bash
# 1. Refresh the package lists and upgrade installed packages.
sudo apt update
sudo apt upgrade

# 2. Install: git, unzip, curl (needed to download the uv installer),
#    libxcb-cursor0 (library that Qt inside PySide6 needs for its X11 window plugin).
sudo apt install git unzip curl libxcb-cursor0

# 3. FUSE 2 for the JetBrains Toolbox AppImage. The package name depends on the release:
sudo apt install libfuse2        # Ubuntu 22.04 and older releases
sudo apt install libfuse2t64     # Ubuntu 24.04 and newer (the package was renamed)
#    On Debian, run "apt search libfuse2" to see which of the two names your release uses.

# 4. Install uv with Astral's official installer, then open a NEW terminal and check it.
curl -LsSf https://astral.sh/uv/install.sh | sh
uv --version
```

> [!CAUTION]
> On Ubuntu 22.04 and newer, **never install the plain `fuse` package**. It can remove desktop
> packages such as GNOME components. Use only the `libfuse2` or `libfuse2t64` library package shown above.

The `curl … | sh` line downloads and runs Astral's installer. If you prefer to read it first, open
`https://astral.sh/uv/install.sh` in a browser. The installer puts `uv` in `~/.local/bin`.

</details>

<details>
<summary><b>🔵 Fedora-based: Fedora Workstation, Fedora spins</b> (commands provided, untested)</summary>

<br>

```bash
# 1. Refresh metadata and upgrade installed packages.
sudo dnf upgrade --refresh

# 2. Install: git, unzip,
#    xcb-util-cursor (library that Qt inside PySide6 needs for its X11 window plugin),
#    fuse and fuse-libs (FUSE 2, required by the JetBrains Toolbox AppImage).
sudo dnf install git unzip xcb-util-cursor fuse fuse-libs

#    If dnf cannot find a package, look up the exact name with: dnf search fuse

# 3. Install uv from the Fedora repository and check it works.
sudo dnf install uv
uv --version

# 4. Check that a Python 3.13 or newer exists (Fedora 42 and newer ship one).
python3 --version
```

> [!NOTE]
> Fedora's packaged `uv` is configured to prefer the **system Python** and **not to download Python
> by itself**. If `python3 --version` shows something older than 3.13, install a managed Python
> manually with `uv python install 3.14` before Step 4.

> [!NOTE]
> **Fedora Atomic editions** (Silverblue, Kinoite, COSMIC Atomic and similar) have an immutable system, so
> `dnf install` does not apply to the host. Layer the packages with `rpm-ostree install git unzip
> xcb-util-cursor fuse fuse-libs uv` and reboot, or work inside a Toolbx or Distrobox container. This
> path is also untested.

</details>

### Step 2 · Install the JetBrains Toolbox App, PyCharm and DataGrip (same on every distribution)

The Toolbox App is not in the distribution repositories. Download the Linux `.tar.gz` from the Toolbox App
page on jetbrains.com into `~/Downloads`, then unpack and start it:

```bash
cd ~/Downloads
tar -xzf jetbrains-toolbox-*.tar.gz
cd jetbrains-toolbox-*/
./jetbrains-toolbox
```

Sign in to your JetBrains account in the Toolbox App, then install **PyCharm** and **DataGrip** from it.
Choose the editions that your licence allows. The Toolbox App is an AppImage; if it refuses to start with a
message about FUSE, repeat the FUSE line from Step 1 (`fuse-libs` on Oracle Linux and Fedora-based systems,
`libfuse2` or `libfuse2t64` on Debian-based systems).

### Step 3 · Get the project (same on every distribution)

Unpack the archive into the PyCharm projects folder, which creates `~/PycharmProjects/Cycloroute`.
(Alternatively clone your Git repository there.)

```bash
mkdir -p ~/PycharmProjects
unzip ~/Downloads/Cycloroute.zip -d ~/PycharmProjects
cd ~/PycharmProjects/Cycloroute
```

### Step 4 · Create the environment with the exact locked versions

`--locked` makes `uv` stop with an error instead of silently changing versions if `uv.lock` and
`pyproject.toml` disagree. Where `uv` is allowed to download Python, it fetches a suitable one (3.13 or
newer) by itself.

```bash
uv sync --locked
```

### Step 5 · Run the tests, then the application

```bash
uv run pytest
uv run main.py
```

All 62 tests should pass (the last line of the output reads `62 passed`). `pytest` is a development
dependency, so `uv sync` installs it; if it is missing, add it once with `uv add --dev pytest`. The GUI tests
run without a screen (Qt's "offscreen" platform) and no test uses the network. The first run of the
application creates `data/cycloroute.db` and `logs/cycloroute.log`. The first analysis of a new route needs
internet access.

### Step 6 · Connect PyCharm

Open the folder `~/PycharmProjects/Cycloroute`. In *Settings → Project → Python Interpreter*, add an
existing interpreter and choose `~/PycharmProjects/Cycloroute/.venv/bin/python`. Create a run
configuration for `main.py`.

### Step 7 · Connect DataGrip

*New → Data Source → SQLite*, set the file to `~/PycharmProjects/Cycloroute/data/cycloroute.db` (it exists
after the first run), and accept *Download missing driver files* when DataGrip offers it.

### 9.3 Troubleshooting

| Symptom | Fix |
|---|---|
| `Could not load the Qt platform plugin "xcb"` | Install the Qt window library from Step 1: `xcb-util-cursor` (Oracle Linux, Fedora-based) or `libxcb-cursor0` (Debian-based). |
| Qt still names another missing library | Run `QT_DEBUG_PLUGINS=1 uv run main.py` and read which library it cannot load. On Oracle Linux find the package with `dnf provides '*/<library-name>*'` and install it; on Debian-based systems use `apt-file search <library-name>`. |
| The window looks wrong under Wayland | Start with the X11 plugin (it runs through XWayland): `QT_QPA_PLATFORM=xcb uv run main.py`. This needs the Qt window library from Step 1. |
| `Unable to find a match: xcb-util-cursor` (or another package) on Oracle Linux | `dnf repolist` must list `ol10_baseos_latest` and `ol10_appstream`. If one is missing, enable it with `sudo dnf config-manager --enable <repository-id>`, then repeat the install. |
| `uv: command not found` after installing | Open a new terminal, or check with `which uv`. The Astral installer puts `uv` in `~/.local/bin`. |
| uv reports that no suitable Python was found | Install one with `uv python install 3.14`, then repeat Step 4. Oracle Linux 10's system Python (3.12) is too old, so this is expected when `uv` came from a package and not from Astral's installer. |
| JetBrains Toolbox does not start | Install FUSE 2 (Step 1) for your distribution family. |
| `The free data service is rate-limiting requests` (HTTP 429) | The elevation or weather service is limiting you. The app already retries twice; wait a minute and try again, or re-run a route that is already cached (keep *Reuse saved route data* ticked). |
| Orange warning `Wind data unavailable ... assumed calm` | The weather service failed or is limiting you, so this run was calculated with no wind. Run it again later. |
| `No place found for '...'` | Check the spelling, add the town or state, and press *Find* again. |
| The window will not close | A search or an analysis is still running. Wait for the status-bar message, then close again (network calls time out after 20 s). |
| `ModuleNotFoundError: No module named 'pytest'` | Add the test runner once with `uv add --dev pytest`, then `uv sync`. |
| The log shows `Routing server ... failed` | The bicycle routing server was unreachable and the OSRM demo server was used instead; see the routing warning in Section 4. The log is `logs/cycloroute.log`. |

<br>

<div align="center">

<sub>Weather data by <a href="https://open-meteo.com/">Open-Meteo.com</a> · Map data © OpenStreetMap contributors (ODbL)</sub>

<p><a href="#top">⬆ back to top</a></p>

</div>
