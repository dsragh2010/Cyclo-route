# Development Notes

## Bugs found while developing

These were discovered and fixed by the author during the initial 10-day build.

| # | Bug | Fix |
|---|---|---|
| 1 | Wind direction is meteorological "blowing FROM" but the physics needs "blowing TOWARDS". A wrong test result (26.68 N instead of 5.51 N) exposed this. | Flip wind direction 180° inside `aerodynamic_drag()` before computing the relative velocity. |
| 2 | Stray module-level `insert_route()` calls in `database.py` (and test code in `api_handler.py`) re-ran on every import, creating 7 duplicate route rows. | Moved all insert calls into functions or `if __name__ == "__main__"` guards. |
| 3 | 775 route points sent for elevation but only 639 values returned — the rest were silently lost. | Results are now keyed by coordinate so each point gets its own elevation, even if the API skips some. |
| 4 | First version sent every route point for elevation and every chunk for wind — ~340 coordinates for a 40 km route (estimate, not measured), triggering HTTP 429. | Elevation only at chunk boundaries, wind once per 5 km, route caching, batched requests. Total drops to ~90 coordinates (about 81 elevation + 8 wind, calculated). Measured example: Chennai to Chengalpattu, 68.1 km = 112 elevation + 14 wind = 126 coordinates. |
| 5 | Indentation bug in the cache code: the `return` statement was inside the `if cached` block, so the code after the block ran even when the condition failed. | Fixed indentation so the return is at the correct level. |
| 6 | A parameter named `bearing` in `database.insert_segment()` shadowed the `physics.bearing()` function name. | Renamed to `bearing_deg`. (In `physics.aerodynamic_drag()` the parameter was `bearing_deg` → `travel_bearing` for clarity, but it was not actually shadowing.) |
| 7 | `CREATE TABLE IF NOT EXISTS` does not alter an existing table — adding a column requires `DROP TABLE` + recreate or `ALTER TABLE`. | Schema migration uses `ALTER TABLE ADD COLUMN` when the table already exists. |

## Issues found in the final AI-assisted code review

These were discovered during the final polishing pass and are either already fixed or remain as known limitations.

| # | Issue | Status |
|---|---|---|
| 1 | `database.create_tables()` and DB reads in `gui.py` had no try/except — a locked or corrupt DB would surface as a traceback. | Fixed: all DB calls now guarded with try/except and friendly dialogs. |
| 2 | Cache read assumed `cached["elevations"]` and `cached["points"]` always exist — a crashed run or hand-edited file raised KeyError. | Fixed: cache read in `_load_route_data()` now uses `.get()` with safe defaults; corrupted entries fall through to re-fetch. |
| 3 | `add_gradients()` divided by `chunk["length"]` — a zero-length chunk from duplicated consecutive points would crash. | Fixed: zero-length chunks get gradient 0. |
| 4 | Missing elevation points were silently forward-filled with no warning to the user. | Fixed: `fill_missing()` now returns a count of filled points; the user sees a warning. |
| 5 | Start == end was not checked before analysis — failed later with "too close together" after network calls. | Fixed: `on_analyse()` now checks coordinates match and rejects early. |
| 6 | Place input for Analyse accepted raw text without requiring a dropdown pick — could analyse the wrong "Salem". | Fixed: both Analyse and Local Knowledge now require a dropdown-chosen place (dict). |
| 7 | Magic numbers (chunk size, thinning step, batch sizes, timeouts, API URLs, GUI defaults) scattered across modules. | Fixed: all moved to `config.py` as named constants. |
| 8 | `print()` statements and no logging module. | Fixed: replaced with `logging` module writing to `logs/cycloroute.log` (gitignored). |
| 9 | Generated data (`data/cycloroute.db`, `data/route_cache.json`, `__pycache__/`, `.idea/`) committed to git. | Fixed: created `.gitignore` and untracked all generated files. |
| 10 | `_load_route_data()` sometimes returned just `chunks` and sometimes `(chunks, warning)` — the caller had to use `isinstance` to tell. | Fixed: now always returns `(chunks, warnings)` where warnings is a list. |
| 11 | Cache entries did not store the number of filled elevation points, so a cached route never re-emitted the "elevation points were missing" warning. | Fixed: cache now stores `"filled"` key; on hit the same warning is re-emitted. |
| 12 | `_get_json()` in `api_handler.py` used `assert` to prove `response` was not `None` after the retry loop. | Fixed: type annotation changed from `Response \| None` to `Response`; the loop always assigns before the code after it can run. |
| 13 | `gui.make_table()` accepted `list` but was called with a `tuple` (the `RESULT_HEADERS` constant), causing a mypy error. | Fixed: signature now accepts `Sequence[str]`. |
| 14 | `QComboBox.lineEdit()` can return `None` per the Qt stubs, but `gui.py` called methods on it without checking. | Fixed: explicit `if line_edit is None: raise RuntimeError("editable QComboBox has no line edit")` after `setEditable(True)`, which guarantees a non-None value. |
| 15 | `_get_run_at_row()` in `gui.py` re-queried the database to find the exact `logged_at` timestamp for a history row, instead of storing it on the cell. | Fixed: `refresh_history()` now stores `(route_id, logged_at)` on the first cell with `Qt.UserRole`; `_get_run_at_row()` deleted. |
| 16 | No test verified that every surface in `SURFACE_OPTIONS` and `KNOWLEDGE_KINDS` has an entry in `SURFACE_CRR`. | Fixed: added `test_surface_options_all_in_crr`. |
| 17 | `[project.scripts]` in `pyproject.toml` defined an entry point `cycloroute` but there was no `[build-system]` to install it. | Fixed: section removed; the README already uses `uv run main.py`. |
| 18 | `_load_route_data()` cache read could crash on malformed entries (list, string, wrong elevations type, wrong length). | Fixed: `_chunks_from_cache()` validates every field and returns None for any unusable entry, falling through to the network path. |
| 19 | `gui.py` read `QTableWidgetItem.text()` without checking for None — two places in `on_toggle_knowledge`. | Fixed: `_table_text()` helper returns "" for missing items. |
| 20 | `gui.py` used `KNOWLEDGE_KINDS.get(kind, {}).get("label", kind)` which could silently return the wrong type. | Fixed: explicit two-step lookup with `effect = KNOWLEDGE_KINDS.get(kind)` then `label = effect["label"] if effect else kind`. |
| 21 | `analysis.py` and `gui.py` imported `sqlite3` directly instead of using `database.DatabaseError`. | Fixed: only `database.py` imports `sqlite3`; callers use `database.DatabaseError`. |
| 22 | `main.py` used `log.error()` for database creation failures, losing the traceback. | Fixed: uses `log.exception()` to preserve the stack trace. |
| 23 | `config.DATA_DIR_NAME` and `config.LOGS_DIR_NAME` were unused constants. | Fixed: deleted. |
| 24 | `analysis.clear_cache()` was an unused function. | Fixed: deleted. |
| 25 | `database.py` imported `pandas` inside `export_logs_csv()` (0.24 s import time). | Fixed: moved to top of module. |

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
