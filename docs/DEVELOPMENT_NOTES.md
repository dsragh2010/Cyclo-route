# Development Notes

## Bugs found and fixed

| # | Bug | Fix |
|---|---|---|
| 1 | Wind direction is meteorological "blowing FROM" but the physics needs "blowing TOWARDS". A wrong test result (26.68 N instead of 5.51 N) exposed this. | Flip wind direction 180° inside `aerodynamic_drag()` before computing the relative velocity. |
| 2 | First version sent every route point for elevation and every chunk for wind — ~340 API calls for a 40 km route, triggering HTTP 429. | Elevation only at chunk boundaries, wind once per 5 km, route caching, batched requests. Total drops to ~90 calls. |
| 3 | `database.create_tables()` and DB reads in `gui.py` had no try/except — a locked or corrupt DB would surface as a traceback. | All DB calls now guarded with try/except and friendly dialogs. |
| 4 | Cache read assumed `cached["elevations"]` and `cached["points"]` always exist — a crashed run or hand-edited file raised KeyError. | Cache read now uses `.get()` with safe defaults; corrupted entries fall through to re-fetch. |
| 5 | `add_gradients()` divided by `chunk["length"]` — a zero-length chunk from duplicated consecutive points would crash. | Added guard: zero-length chunks get gradient 0. |
| 6 | Missing elevation points were silently forward-filled with no warning to the user. | `fill_missing()` now returns a count of filled points; the user sees a warning. |
| 7 | Start == end was not checked before analysis — failed later with "too close together" after network calls. | `on_analyse()` now checks coordinates match and rejects early. |
| 8 | Place input for Analyse accepted raw text without requiring a dropdown pick — could analyse the wrong "Salem". | Both Analyse and Local Knowledge now require a dropdown-chosen place (dict). |
| 9 | Magic numbers (chunk size, thinning step, batch sizes, timeouts, API URLs, GUI defaults) scattered across modules. | All moved to `config.py` as named constants. |
| 10 | `print()` statements and no logging module. | Replaced with `logging` module writing to `logs/cycloroute.log` (gitignored). |
| 11 | `database.insert_segment()` parameter named `bearing` shadowed `physics.bearing()` function name. | Renamed to `bearing_deg`. |
| 12 | Generated data (`data/cycloroute.db`, `data/route_cache.json`, `__pycache__/`, `.idea/`) committed to git. | Created `.gitignore` and untracked all generated files. |

## Design decisions

| Decision | Reason |
|---|---|
| **Deterministic physics over ML** | The physics formulas are transparent, testable, and explainable. A senior reviewer can verify each number. ML would be a black box. |
| **Geocode returns candidates** | "Salem" exists many times. Returning a list lets the user pick the right one instead of silently analysing the wrong place. |
| **~500 m chunking** | Elevation data is ~90 m resolution; shorter chunks would be noise. Longer chunks would lose gradient detail. 500 m is a balance. |
| **Cache and rate-limit strategy** | Free APIs have strict limits. Caching routes, sampling wind every 5 km, and batching elevation requests keep us well under the limits. |
| **`segment_logs` as a future ML dataset** | Every analysis stores inputs and outputs side by side, one row per chunk. Over time this becomes a labelled dataset for training a predictive model. |
| **Soft delete for local knowledge** | Resolved reports are marked `is_active = 0`, never deleted. This preserves history and lets you reactivate a report if the problem returns. |
| **One-way dependency direction** | `gui`, `main`, and `analysis` depend on the other modules, never the reverse. This keeps the codebase clean and testable. |
| **QThread for network work** | Network calls can take seconds. Running them on a background thread keeps the GUI responsive. Results return through Qt signals. |
| **Named constants in `config.py`** | Centralising magic numbers makes them easy to change and explain to a reviewer. Physics constants stay in `physics.py` because they are part of the formulas. |
| **`?` placeholders in SQL** | Never f-strings for SQL values. Parameterised queries prevent SQL injection and handle type conversion. |
