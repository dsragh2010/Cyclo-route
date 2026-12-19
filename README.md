<a id="top"></a>

<div align="center">

# 🚴 CycloRoute

### A physics-based cycling route analyser

*Compare cycling routes by real effort, not just distance. CycloRoute includes terrain, road surface and wind in its estimates.*

<p>
  <img src="https://img.shields.io/badge/Python-3.13%2B-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.13+">
  <img src="https://img.shields.io/badge/GUI-PySide6-41CD52?style=for-the-badge&logo=qt&logoColor=white" alt="PySide6">
  <img src="https://img.shields.io/badge/Database-SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite">
  <img src="https://img.shields.io/badge/Tests-pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white" alt="pytest">
</p>
<p>
  <img src="https://img.shields.io/badge/Tested%20on-Linux%20only-FCC624?style=for-the-badge&logo=linux&logoColor=black" alt="Tested on Linux only">
  <img src="https://img.shields.io/badge/APIs-Free%20%26%20open--source-2EA44F?style=for-the-badge&logo=openstreetmap&logoColor=white" alt="Free and open-source APIs">
  <img src="https://img.shields.io/badge/License-MIT-blue?style=for-the-badge" alt="MIT License">
</p>

**By S. Raghuveer** · Class 11 Computer Science Project

[✨ Features](#-features) · [🚀 Quick start](#-quick-start) · [⚙️ How it works](#️-how-it-works) · [📐 Physics](#-physics-formulas) · [🌐 Services](#-online-services) · [💾 Local data](#-local-data) · [📚 References](#-references)

</div>

<p align="center">
  <img src="docs/screenshot.png" alt="CycloRoute main window" width="820">
</p>

> [!WARNING]
> **Tested on Linux only.** CycloRoute has been developed and tested only on Linux. Any instructions, commands, file paths or behaviour described here for **macOS** or **Windows** have **not been tested** and may be wrong.

---

## 📖 Table of contents

- [💡 What it does](#-what-it-does)
- [✨ Features](#-features)
- [🚀 Quick start](#-quick-start)
- [⚙️ How it works](#️-how-it-works)
- [🏁 Route comparison and ranking](#-route-comparison-and-ranking)
- [📐 Physics formulas](#-physics-formulas)
- [🛠️ Tech stack](#️-tech-stack)
- [🌐 Online services](#-online-services)
- [🗂️ Project structure](#️-project-structure)
- [💾 Local data](#-local-data)
- [🖥️ Platform support](#️-platform-support)
- [⚠️ Limitations](#️-limitations)
- [📄 Further docs](#-further-docs)
- [📚 References](#-references)

---

## 💡 What it does

Normal map apps only show a route's distance and travel time. But for a cyclist, a flat 60 km ride and a hilly 60 km ride feel completely different. CycloRoute estimates how much **energy** and **time** a cycling route really takes by looking at:

| | Factor | Why it matters |
|:---:|---|---|
| ⛰️ | **Terrain** | Gravity on slopes: going uphill costs more, going downhill is easier |
| 🛣️ | **Road surface** | Rolling resistance is very different on asphalt, mud and sand |
| 🌬️ | **Wind** | Air drag grows with the square of speed, so a headwind costs much more than a tailwind saves |
| 📍 | **Local knowledge** | Riders can report waterlogged roads, potholes and similar problems, and the app adjusts the calculation for those areas |

---

## ✨ Features

- 🔎 **Typo-proof place search:** type a place, press <kbd>Enter</kbd>, then pick the correct match from a dropdown. The exact coordinates of your choice are used for routing.
- 🧮 **Physics engine** (`cycloroute/physics.py`): calculates all the forces. It does no input or output, so it is easy to test on its own.
- 🧩 **Route analysis** (`cycloroute/analysis.py`): ties everything together. It builds chunks, fetches wind data, applies local knowledge and runs the physics.
- 🏁 **Route ranking:** compares up to three alternative routes and explains in plain words why one ranks above another.
- 📍 **Local knowledge:** in the *Local knowledge* tab, add reports for waterlogging, potholes, loose gravel or roadworks at a latitude/longitude, with a radius from 10 m to 10 km. Notes are optional and reports can be removed. Reports stay on your device. Chunks inside a report's area get a worse road surface, a lower speed, or both, during analysis.
- 🗃️ **History and logging:** every analysed alternative is saved to SQLite. The *History* tab lists the 50 most recent runs, reloads a run's chunk details and exports segment logs to CSV.
- 🖼️ **Modern GUI** (`cycloroute/gui.py`): three tabs (*Analyse*, *Local knowledge* and *History*), an elevation profile graph and a per-chunk results table, all on translucent rounded cards.
- 🛟 **Resilient networking:** place search, routing and elevation each have a fallback service. If wind data can't be fetched, the run assumes calm wind and shows a warning. Error messages name the service that failed.
- 🔒 **Private local data:** data is kept in per-user folders that only your user account can access.
- ✅ **Tests:** pytest covers the physics, the database, API failure handling, route ranking, file-privacy protections and GUI behaviour. The tests work offline.

---

## 🚀 Quick start

### Requirements

- 🐍 **Python 3.13** or newer
- 📦 **[uv](https://docs.astral.sh/uv/)** package manager
- 🌐 An **internet connection** (needed for route analysis)

### Install and run

From the project folder:

```bash
# 1. Install the app and its development dependencies
uv sync --dev

# 2. Launch the app
uv run cycloroute
```

<details>
<summary><b>Other ways to run it</b></summary>

<br>

```bash
# Compatibility launcher
uv run main.py

# Run the offline test suite
uv run pytest
```

</details>

> [!NOTE]
> These commands have been checked on **Linux** only. They will probably work on macOS and Windows too, but that has not been tested.

### Using the app

1. Type a starting place in **FROM** and press <kbd>Enter</kbd>, then pick the right suggestion.
2. Do the same for **TO**.
3. Set **RIDER + BIKE** mass and **CRUISING SPEED**, then click **Analyse routes →**.
4. Compare the ranked routes in **ROUTE COMPARISON**, then select a route to see its elevation profile and chunk-by-chunk effort.

> [!TIP]
> Picking from the dropdown avoids spelling mistakes and differences in how people write place names, because analysis uses the exact coordinates of the place you choose.

---

## ⚙️ How it works

The app gets a cycling route between the two chosen places and splits it into chunks of about **500 m**. For each chunk it works out three forces the cyclist has to push against:

1. **Gravitational resistance:** the part of the rider's weight that acts along the slope
2. **Rolling resistance:** friction between the tyres and the road surface
3. **Aerodynamic drag:** air resistance, adjusted for wind speed and direction

From these forces it calculates the **time**, **energy** and **power** for each chunk, then adds them up for the whole route. The analysis runs on a **separate background thread**, so the window doesn't freeze while data is downloaded.

### The pipeline

```mermaid
flowchart LR
    A[📝 Place names] --> B[🔎 Pick coordinates]
    B --> C[🗺️ Get cycling routes]
    C --> D[✂️ Split into chunks]
    D --> E[⛰️ Elevation and gradient]
    E --> F[🌬️ Wind data]
    F --> G[📍 Local knowledge]
    G --> H[🧮 Forces, time, energy]
    H --> I[🗃️ Save to SQLite]
    I --> J[📊 Show results]
```

---

## 🏁 Route comparison and ranking

CycloRoute asks for up to **three** alternative cycling routes. It tries **OpenStreetMap Routing** first. If that fails or returns no usable route, it tries the **OSRM public demo server**. If both fail, the app reports the connection error.

| Rule | Detail |
|---|---|
| **Score** | 50% riding time and 50% pedalling energy, each min-max normalised |
| **Order** | The lowest score ranks first |
| **Tie-breaks** | Lower energy wins first, then lower time |
| **Distance** | Shown in the table, but not part of the score |
| **Explanation** | Each row shows the total climb and a short reason based on the route's totals |

> [!NOTE]
> Speed is fixed in the physics model, so differences in time mostly come from distance, while climbing changes the energy. Local-knowledge reports can lower the speed on the chunks they affect. Requests are capped at `MAX_ROUTES = 3`, but a routing service may return fewer alternatives, sometimes just one, so the table can have fewer than three rows.

---

## 📐 Physics formulas

These come from **Class 11 NCERT Physics** (Laws of Motion; Work, Energy and Power):

| Force | Formula |
|---|---|
| Gravitational resistance | $F_g = m \cdot g \cdot \sin\theta$ |
| Rolling resistance | $F_r = C_{rr} \cdot m \cdot g \cdot \cos\theta$ |
| Aerodynamic drag | $F_a = \tfrac{1}{2} \cdot \rho \cdot C_d \cdot A \cdot v_{rel} \cdot \lvert v_{rel} \rvert$ |

<details>
<summary><b>What the symbols mean</b></summary>

<br>

| Symbol | Meaning | Value |
|---|---|---|
| $g$ | Acceleration due to gravity | 9.81 m/s² |
| $\theta$ | Slope angle | from elevation data |
| $C_{rr}$ | Rolling-resistance coefficient | depends on the road surface |
| $\rho$ | Air density | 1.225 kg/m³ |
| $C_d$ | Drag coefficient | 0.9 |
| $A$ | Frontal area | 0.4 m² |
| $v_{rel}$ | Bicycle speed relative to the air, along the direction of travel (positive or negative) | from speed and wind |

Because $v_{rel}$ can be negative, a strong tailwind can actually *help* the rider in the model.

</details>

For each chunk:

| Quantity | Calculation |
|---|---|
| Pedal force | $\max(F_g + F_r + F_a,\ 0)$: on downhills the rider coasts, so the pedal force is zero |
| Time | distance ÷ speed |
| Energy | force × distance |
| Power | energy ÷ time |

---

## 🛠️ Tech stack

| Tool | Purpose |
|---|---|
| <img src="https://cdn.simpleicons.org/python" width="16"> **Python 3.13+** | Programming language |
| <img src="https://cdn.simpleicons.org/qt" width="16"> **PySide6** | GUI framework (Qt 6) |
| <img src="https://cdn.simpleicons.org/sqlite" width="16"> **SQLite** | Local database for history, reports and the route cache |
| <img src="https://cdn.simpleicons.org/pytest" width="16"> **pytest** | Test suite |
| <img src="https://cdn.simpleicons.org/python" width="16"> **requests** | HTTP calls to the web services |
| <img src="https://cdn.simpleicons.org/pandas" width="16"> **pandas** | CSV export (falls back to the standard library if pandas is missing) |
| <img src="https://cdn.simpleicons.org/uv" width="16"> **uv** | Package and project management |
| <img src="https://cdn.simpleicons.org/pycharm" width="16"> **PyCharm** | IDE used for development |

---

## 🌐 Online services

Every online service CycloRoute uses is **free**, needs **no API key** and runs on **open-source** software:

| Service | Used for | Open-source project | Licence |
|---|---|---|---|
| [Photon](https://photon.komoot.io/) | Main place-name search | komoot/photon | Apache-2.0 |
| [Nominatim](https://nominatim.openstreetmap.org/) | Backup place-name search | osm-search/Nominatim | GPL-2.0 |
| [OpenStreetMap Routing](https://routing.openstreetmap.de/) (FOSSGIS) | Main cycling-route service | Project-OSRM/osrm-backend | BSD-2-Clause |
| [OSRM public demo server](https://router.project-osrm.org/) | Backup cycling-route service | Project-OSRM/osrm-backend | BSD-2-Clause |
| [Open-Meteo](https://open-meteo.com/) | Elevation and wind data | open-meteo/open-meteo | AGPL-3.0 |
| [OpenTopoData](https://www.opentopodata.org/) | Backup elevation data | ajnisbet/opentopodata | MIT |
| [OpenStreetMap](https://www.openstreetmap.org/) | Road network and place names | openstreetmap | ODbL (data) |

> [!IMPORTANT]
> The public servers are free for fair, light use under each provider's usage policy. **Open-Meteo's free API is for non-commercial use only.** Every service can be self-hosted from its open-source code if needed.

---

## 🗂️ Project structure

```text
Cyclo-route/
├── src/cycloroute/      📦 Installable application package
│   ├── main.py          ▶️  Starts the app and sets up logging and the database
│   ├── gui.py           🖼️  PySide6 window with 3 tabs
│   ├── analysis.py      🧩 Builds chunks and runs the analysis pipeline
│   ├── ranking.py       🏁 Scores and explains route alternatives
│   ├── physics.py       🧮 Force and geometry calculations (pure maths, no I/O)
│   ├── api.py           🌐 Place search, routing, elevation and wind services
│   ├── database.py      🗃️  SQLite history, reports and CSV export
│   ├── paths.py         📁 Per-user data, cache and log folders
│   ├── security.py      🔒 File-permission and ownership checks
│   ├── config.py        ⚙️  Constants and settings
│   └── models.py        🧱 Simple data classes
├── main.py              🚪 Compatibility launcher (uv run main.py)
├── tests/               ✅ Offline test suite
└── docs/                📄 Development and security notes
```

---

## 💾 Local data

On first launch, the app creates its own data, cache and log folders:

| Platform | Data (database) | Cache (route cache) | Logs |
|---|---|---|---|
| 🐧 **Linux / POSIX** (tested) | `~/.local/share/cycloroute/` | `~/.cache/cycloroute/` | `~/.local/state/cycloroute/` |
| 🍎 **macOS** (untested) | `~/Library/Application Support/CycloRoute/` | `~/Library/Caches/CycloRoute/` | `~/Library/Logs/CycloRoute/` |
| 🪟 **Windows** (untested) | `%APPDATA%/CycloRoute/` | `%LOCALAPPDATA%/CycloRoute/Cache/` | `%LOCALAPPDATA%/CycloRoute/Logs/` |

On Linux, absolute values of `XDG_DATA_HOME`, `XDG_CACHE_HOME` and `XDG_STATE_HOME` replace the matching base folders.

- 🗃️ **Everything is stored in SQLite:** history, local reports and the route cache (`route_cache.db`).
- 🔒 **Owner-only access:** on POSIX systems, app folders are set to `0700` and files to `0600`.
- 🚫 **Safety checks:** the app refuses symlinks and, on POSIX systems, files owned by another user.
- ♻️ **Legacy migration:** if an old `data/` folder in the project contains a `cycloroute.db` that can be copied, the app copies it to the new location without replacing any existing file.

> [!CAUTION]
> The macOS and Windows folder paths above come from the code but **have not been tested** on those systems.

---

## 🖥️ Platform support

| Platform | Status |
|---|---|
| 🐧 Linux | ✅ **Tested.** Development and the test suite were run on Linux |
| 🍎 macOS | ⚠️ **Untested.** Claims and commands may not be correct |
| 🪟 Windows | ⚠️ **Untested.** Claims and commands may not be correct |

The project has been **tested only on Linux**. Anything in this README about macOS or Windows (commands, folder paths, file permissions or behaviour) is based on how the code is written, not on testing, and **might not be correct**.

---

## ⚠️ Limitations

- 🚲 **Constant speed:** the rider's speed is fixed; speeding up, braking and traffic are not modelled
- ⬇️ **Downhill is free:** coasting downhill costs zero energy in the model (braking losses are ignored)
- 🌀 **Fixed aerodynamic values:** $C_d$, frontal area and air density are constants
- 🌬️ **Current wind only:** uses the wind right now, not a forecast for a later start time
- 🗺️ **No map view:** results are shown as numbers, a graph and a table
- 📏 **Not checked against real data:** the model hasn't been compared with readings from a real power meter
- 🐧 **Linux only tested:** macOS and Windows have not been tested

---

## 📄 Further docs

- 🧑‍💻 [Development notes](docs/DEVELOPMENT_NOTES.md)
- 🔒 [Security and privacy](docs/SECURITY.md)
- ⚖️ [License (MIT)](LICENSE)

---

## 📚 References

1. NCERT Physics Class 11, chapters on Laws of Motion and on Work, Energy and Power
2. Wilson, D. G., *Bicycling Science*, 3rd ed., MIT Press
3. Open-Meteo.com Weather API: <https://open-meteo.com>
4. OpenStreetMap: <https://www.openstreetmap.org>
5. Python Documentation: <https://docs.python.org/3/>
6. PySide6 Documentation: <https://doc.qt.io/qtforpython-6/>

---

<div align="center">

<sub>Weather data by <a href="https://open-meteo.com/">Open-Meteo.com</a> · Map data © OpenStreetMap contributors (ODbL)</sub>

<sub>Made with ❤️ and Class 11 physics by S. Raghuveer</sub>

**[↑ Back to top](#top)**

</div>
