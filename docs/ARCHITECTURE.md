# Architecture

## Module responsibilities

| Module | Job | Depends on |
|---|---|---|
| `main.py` | Start-up: logging, database tables, show the window | `database`, `gui` |
| `gui.py` | PySide6 MainWindow: three tabs, elevation profile, background `QThread` | `config`, `database`, `analysis`, `api_handler`, `physics`, `models` |
| `analysis.py` | Build ~500 m chunks, apply local knowledge, run the physics pipeline | `config`, `database`, `api_handler`, `physics`, `models` |
| `physics.py` | Pure force and geometry maths; no I/O | (none) |
| `api_handler.py` | All network calls: place search, routing, elevation, wind | `config`, `models` |
| `database.py` | All SQLite reads and writes, schema creation and migration | `models` |
| `config.py` | Named constants: API URLs, timeouts, chunk size, GUI defaults | (none) |
| `models.py` | Shared type aliases and TypedDicts (Point, Wind, Chunk, Place, LogRow, Totals, AnalysisResult) | (none) |

**Dependency direction:** `gui`, `main` and `analysis` depend on the other modules, never the reverse. `models.py` imports nothing from the project.

**Error handling:** `database.DatabaseError` is an alias for `sqlite3.Error` so that only `database.py` imports `sqlite3` directly. Callers use `database.DatabaseError` for their except clauses.

## Data flow

```
User types places → PlaceSelector searches (Photon → Nominatim)
    → OSRM bicycle route → thin to every 3rd point
    → chunk boundaries (~500 m) → elevation at boundaries (Open-Meteo → OpenTopoData)
    → chunks with gradient → wind every 5 km (Open-Meteo)
    → apply active local knowledge → physics per chunk
    → save to segment_logs → show summary tiles, profile, and table
```

## Database schema (ER diagram)

```mermaid
erDiagram
    routes {
        int id PK
        text name
        text start_point
        text end_point
    }
    segments {
        int id PK
        int route_id FK
        real length
        real gradient
        real bearing
        text surface
        real lat
        real lon
    }
    conditions {
        int id PK
        int segment_id FK
        real wind_speed
        real wind_direction
        text fetched_at
    }
    local_knowledge {
        int id PK
        int segment_id FK "optional"
        real lat
        real lon
        real radius_m
        text kind
        text note
        text reported_at
        int is_active
    }
    segment_logs {
        int id PK
        int route_id FK
        int chunk_index
        real length
        real gradient
        text surface
        real wind_speed
        real wind_direction
        real rider_mass
        real v_bike
        real force_gravity
        real force_rolling
        real force_aero
        real power
        real time_s
        text logged_at
    }
    routes ||--o{ segments : "has"
    segments ||--o{ conditions : "has"
    routes ||--o{ segment_logs : "has"
```

**Active tables:** `routes`, `local_knowledge`, `segment_logs`.

**Reserved tables** (kept with working functions but not written by the current analysis): `segments`, `conditions`.
