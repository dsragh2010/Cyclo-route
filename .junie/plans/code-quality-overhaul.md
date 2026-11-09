---
sessionId: session-261109-091121-o3f3
---

# Requirements

## Overview
Make the entire CycloRoute repository pass `ruff` (all rules), `mypy --strict`, `pylint` (10/10), and PyCharm inspections. Fix real robustness bugs along the way. The app's behaviour must not change except where explicitly specified.

## Baseline (Phase 0)
- **Tests**: 67 passed
- **ruff check**: All checks passed (default config only)
- **mypy**: Success without strict
- **pylint**: 7.39/10 (no-name-in-module for PySide6, missing docstrings, line-too-long, broad-exception-caught, unused args, etc.)

## Target (Final Gate)
- `uv run ruff check .` → "All checks passed!"
- `uv run ruff format --check .` → "Already formatted."
- `uv run mypy` → "Success: no issues found"
- `uv run pylint ...` → 10.00/10 with no messages
- `QT_QPA_PLATFORM=offscreen uv run pytest -q` → all tests passed

## Scope

### In Scope
- Phase 1: Tool configuration (pyproject.toml linter settings, ruff format)
- Phase 2: Real bugs (cache validation, None handling, broad excepts, unused code, pandas import)
- Phase 3: Full typing for mypy --strict (models.py, annotations everywhere)
- Phase 4: Ruff all-rules + pylint cleanup (function splitting, keyword-only params, docstrings, test fixes)
- Phase 5: PyCharm inspection warnings
- Phase 6: Documentation updates (README, CHANGELOG, ARCHITECTURE, DEVELOPMENT_NOTES)

### Out of Scope
- Changing user-visible text
- Changing the database schema
- Changing the route-cache file format
- Changing the public signature of `analyse_route` (except making last 3 params keyword-only)
- Hand-editing uv.lock
- Touching .idea/

# Technical Design

## Current Implementation
The project is a PySide6 desktop app with 7 source files (main.py, gui.py, analysis.py, api_handler.py, database.py, physics.py, config.py), conftest.py, and 5 test files. It uses uv for dependency management, Python 3.13, SQLite for persistence, and free APIs (Nominatim, OSRM, Open-Meteo, OpenTopoData, Photon) for geospatial data.

Key patterns:
- One-way dependency: gui/main/analysis depend on the other modules, never the reverse
- QThread for background network work, Qt signals for thread-safe callbacks
- Route cache in JSON (data/route_cache.json)
- SQLite with PRAGMA foreign_keys = ON, contextmanager for connections
- TypedDict in config.py for KnowledgeKind

## Phase 1: Tool Configuration
Replace pyproject.toml linter sections with the strict configuration from the spec. Key changes:
- `[tool.ruff.lint]`: `select = ["ALL"]` with targeted ignores (COM812, CPY, D203, D213, DTZ005, EM101, EM102, ISC001, TRY003)
- `[tool.mypy]`: `strict = true`, explicit `files` list
- `[tool.pylint]`: extension-pkg-allow-list for PySide6, generated-members for Qt signals, max-line-length 120
- Per-file ignores for tests (S101, ANN, ARG, D, FBT, etc.)
- After config: run `ruff format .` once

## Phase 2: Bug Fixes

### 2.1 Cache Validation (analysis.py)
Extract `_chunks_from_cache(entry: object) -> tuple[list[Chunk], list[str]] | None`:
- Validates: entry is dict, points is list of [lat,lon] number pairs, elevations is list of numbers, len(elevations) == len(chunks)+1, filled is int
- Returns None for ANY unusable entry → caller falls through to network path
- Add parametrised test with 5 malformed shapes

### 2.2 GUI None Handling (gui.py)
- `_table_text(table, row, col) -> str` helper returns "" for missing QTableWidgetItem
- Replace `KNOWLEDGE_KINDS.get(kind, {}).get("label", kind)` with explicit two-step lookup

### 2.3 DatabaseError (database.py, analysis.py, gui.py, main.py)
- `database.DatabaseError = sqlite3.Error` alias
- Replace `import sqlite3` in analysis.py/gui.py with `database.DatabaseError`
- Replace `except Exception` with `except (database.DatabaseError, OSError)` in gui.py (7 places) and main.py (1 place)
- main.py: `log.exception(...)` instead of `log.error(...)`
- Keep TaskThread.run catch-all (background thread must never die silently)

### 2.4 Unused Code
- Delete `DATA_DIR_NAME`, `LOGS_DIR_NAME` from config.py
- Delete `analysis.clear_cache()`
- Fix any mentions in README/docs

### 2.5 Pandas Import (database.py)
- Move `import pandas` to top of module
- Type `path` as `str | os.PathLike[str]`

## Phase 3: Full Typing

### 3.1 models.py (new file)
```python
Point = tuple[float, float]
Wind = tuple[float, float]
Chunk = dict[str, Any]
ProgressCallback = Callable[[str], None]


class Place(TypedDict):
    display_name: str
    lat: float
    lon: float


class LogRow(TypedDict):
    # 14 columns from database.LOG_COLUMNS
    ...


class Totals(TypedDict):
    distance_m: float
    energy_j: float
    time_s: float
    avg_power_w: float
    climb_m: float


class AnalysisResult(TypedDict):
    start: Place
    end: Place
    route_id: int | None
    run_at: str | None
    chunks: list[Chunk]
    totals: Totals
    profile: list[tuple[float, float]]
    warnings: list[str]
```

### 3.2 Key Annotations
- `database.get_connection() -> Iterator[sqlite3.Connection]`
- `_new_id(cursor: sqlite3.Cursor) -> int` raises RuntimeError if lastrowid is None
- `api_handler._batches[T](items: list[T], size: int) -> Iterator[list[T]]` (Python 3.13 generic syntax)
- `gui.run_task` takes `Callable[[ProgressCallback], object]`
- Qt overrides: `paintEvent(self, event: QPaintEvent)`, `closeEvent(self, event: QCloseEvent)`

### 3.3 Widget Attributes
Declare all widget attributes in `__init__` for MainWindow, PlaceSelector, ProfileWidget, StatTile.

### 3.4 Test Fixes
- Assert `logged_at is not None` before use
- `QApplication.instance()` isinstance check
- Use `errors` fixture list instead of attaching to window
- Import ApiError from api_handler
- Patch on real modules (time.sleep, requests.get)
- `run()` takes explicit keyword args

## Phase 4: Ruff + Pylint Cleanup

### Function Splitting
- `analyse_route`: split into `_fetch_winds`, `_load_reports`, `_apply_physics`, `_summarise`, `_save_run` (each <40 lines, ≤15 locals)
- `_build_analyse_tab`: split into `_build_input_card`, `_build_result_area`
- Make `progress`, `use_cache`, `bias` keyword-only in `analyse_route`

### Keyword-Only / FBT Fixes
- `make_item(text, *, numeric=False)`
- `set_local_knowledge_active(report_id, *, is_active)`
- `_load_route_data(..., *, use_cache)`

### Code Quality
- PERF401: list comprehension/extend in `to_points`, `chunks_from_points`, `boundary_points`, `geocode_location`, `_elevations_open_topo_data`
- SIM108: ternary in `add_gradients`
- PTH123: `Path.read_text`/`write_text` with encoding
- PLR2004: magic values → named constants in config.py
- `paintEvent`: `painter.setClipRect(event.rect())`

### Docstrings
Every module, class, public function/method: one-sentence imperative, ends with period.

### Test Fixes
- PT018: split composite asserts
- PT011: `pytest.raises(match=...)`
- `@pytest.mark.usefixtures("temp_db")` for unused fixture params
- `@pytest.fixture(name="window")` to avoid redefined-outer-name
- Shared log-row factory in conftest.py
- `MainWindow.wait_for_tasks(timeout_ms)` public method
- `test_insert_segment_logs_is_all_or_nothing` with `pytest.raises`

### Allowed Suppressions
- BLE001/broad-exception-caught on TaskThread.run (background thread)
- invalid-name on paintEvent/closeEvent (Qt API)
- too-many-instance-attributes on MainWindow (Qt window owns widgets)
- S608 on f-string SQL in database.py (constant column lists only)

## Phase 5: PyCharm Inspections
Fix: unused imports/locals, PEP 8, instance attributes outside __init__, broad excepts, shadowed names, unresolved attributes, static methods, unexpected types. Note: cannot read IDE Problems window directly.

## Phase 6: Documentation
- README.md: add pylint/pandas-stubs to tools table, add models.py to project tree, update test count, proofread all claims
- CHANGELOG.md: new entries for cache fix, strict typing, linter config, removed unused code
- docs/ARCHITECTURE.md: add models.py, database.DatabaseError
- docs/DEVELOPMENT_NOTES.md: add cache-validation to review table

# Delivery Steps

### ✓ Step 1: Phase 1: Tool configuration
Replace pyproject.toml linter config with the strict configuration from the spec, then run `ruff format .`.

- Delete existing `[tool.ruff]`, `[tool.mypy]`, `[[tool.mypy.overrides]]` sections in pyproject.toml.
- Add the complete `[tool.ruff]`, `[tool.ruff.lint]`, `[tool.ruff.lint.pylint]`, `[tool.ruff.lint.pep8-naming]`, `[tool.ruff.lint.per-file-ignores]`, `[tool.mypy]` with `strict = true`, `[[tool.mypy.overrides]]` for test modules, `[tool.pylint.*]` sections as specified.
- Keep `[project]` and `[dependency-groups]` intact.
- Run `uv run ruff format .` once to format the entire codebase.
- Verify: ruff check shows ~170 findings, mypy shows ~138 errors, pylint ~9.2/10 (expected RED state).

### ✓ Step 2: Phase 2: Real bugs and robustness fixes
Fix cache validation, None handling, broad excepts, unused code, and pandas import location.

**2.1 Cache validation** - `analysis.py`:
- Extract cache-reading into `_chunks_from_cache(entry: object) -> tuple[list[Chunk], list[str]] | None`.
- Return None for: not a dict, points not a list of [lat,lon] pairs, elevations not a list of numbers, len(elevations) != len(chunks)+1, filled not an int.
- Caller falls through to network path on None.
- Add parametrised test in `test_analysis.py` with 5 malformed shapes.

**2.2 GUI None handling** - `gui.py`:
- Add `_table_text(table, row, col) -> str` helper that returns "" for missing item.
- Replace two `self.kn_table.item(row, col).text()` calls in `on_toggle_knowledge`.
- Replace `KNOWLEDGE_KINDS.get(kind, {}).get("label", kind)` in `refresh_knowledge` with explicit `effect = ...; label = effect["label"] if effect else kind`.

**2.3 DatabaseError** - `database.py`, `analysis.py`, `gui.py`, `main.py`:
- Add `DatabaseError = sqlite3.Error` in database.py.
- Replace `import sqlite3` in analysis.py and gui.py with `database.DatabaseError`.
- Replace 7 `except Exception` in gui.py and 1 in main.py with `except (database.DatabaseError, OSError) as exc`.
- In main.py use `log.exception(...)` instead of `log.error(...)`.
- Keep one deliberate catch-all: TaskThread.run in gui.py.

**2.4 Unused code** - `config.py`, `analysis.py`:
- Delete `DATA_DIR_NAME` and `LOGS_DIR_NAME` from config.py.
- Delete `analysis.clear_cache()`.
- Grep README and docs for mentions; fix any.

**2.5 Pandas import** - `database.py`:
- Move `import pandas` from inside `export_logs_csv` to the top of the module.
- Type `path` parameter as `str | os.PathLike[str]`.

Gate: `uv run pytest -q` all green including the new cache test.

### ✓ Step 3: Phase 3: Full typing for mypy --strict
Create models.py and annotate every function for mypy --strict compliance.

**3.1 models.py** - new file with types only:
- `Point = tuple[float, float]`, `Wind = tuple[float, float]`, `Chunk = dict[str, Any]`.
- `ProgressCallback = Callable[[str], None]`.
- TypedDicts: `Place`, `LogRow`, `Totals`, `AnalysisResult`.
- Add "models.py" to mypy `files` list.

**3.2 Annotate all functions**:
- `database.py`: `get_connection() -> Iterator[sqlite3.Connection]`, `_new_id(cursor) -> int` that raises RuntimeError if lastrowid is None, used in 4 insert_* functions. `_rows_to_dicts`, `_get_json` → Any. `export_logs_csv` path typed.
- `api_handler.py`: `geocode_* -> list[Place]`, `get_route -> list[list[float]]`, `get_elevations -> list[float | None]`, `get_wind_for_points -> list[Wind]`, `_batches[T]` generic.
- `analysis.py`: All functions typed with models types.
- `gui.py`: Qt overrides typed with QPaintEvent, QCloseEvent. `run_task` takes `Callable[[ProgressCallback], object]`.

**3.3 Widget attribute declarations**:
- Declare every widget attribute of MainWindow, PlaceSelector, ProfileWidget, StatTile in `__init__` or as class-level annotations.

**3.4 Test fixes**:
- Assert `logged_at is not None` before use.
- `QApplication.instance()` needs isinstance check.
- Stop attaching `errors` to window; use an `errors` fixture list.
- Import ApiError from api_handler, not gui.
- Patch `time.sleep` and `requests.get` on real modules.
- `run()` in test_analysis takes explicit keyword args.
- Annotate `values: list[float | None]`.

Gate: `uv run mypy` prints "Success: no issues found".

### ✓ Step 4: Phase 4: Ruff (all rules), pylint, structure, docstrings
Fix all ruff and pylint findings by changing code, not suppressing.

**Function splitting**:
- `analysis.analyse_route`: split into `_fetch_winds`, `_load_reports`, `_apply_physics`, `_summarise`, `_save_run`. Make `progress`, `use_cache`, `bias` keyword-only (`*`).
- `gui._build_analyse_tab`: split into `_build_input_card` and `_build_result_area`.

**Keyword-only and FBT fixes**:
- `make_item(text, *, numeric=False)`, `set_local_knowledge_active(report_id, *, is_active)`, `_load_route_data(..., *, use_cache)`.
- Update callers in gui.py and tests.

**Code quality fixes**:
- Replace lambdas with unused args by named functions (e.g. `_ignore_progress`).
- PERF401: list comprehension/extend in `to_points`, `chunks_from_points`, `boundary_points`, `geocode_location`, `_elevations_open_topo_data`.
- SIM108 in `add_gradients`.
- PTH123: use `Path.read_text`/`write_text` with encoding.
- PLR2004: magic values become named constants in config.py (HTTP statuses, MAX_ATTEMPTS, RETRY_STATUSES, MIN_SEARCH_CHARS, min profile points).
- `paintEvent`: use `painter.setClipRect(event.rect())`.

**Docstrings**: Every module, class, public function/method gets a one-sentence imperative docstring ending with a period.

**Test fixes**:
- Split composite asserts (PT018), give pytest.raises a `match=` (PT011).
- Replace unused fixture params with `@pytest.mark.usefixtures("temp_db")`.
- Module-level fixtures with `@pytest.fixture(name="window")`.
- Move imports from inside test functions to top.
- Shared log-row factory fixture in conftest.py.
- `MainWindow.wait_for_tasks(timeout_ms)` public method for tests.
- Rewrite `test_insert_segment_logs_is_all_or_nothing` with `pytest.raises`.

**Allowed suppressions** (with reason comments):
- BLE001/broad-exception-caught on TaskThread.run.
- invalid-name on paintEvent/closeEvent.
- too-many-instance-attributes on MainWindow.
- S608 on f-string SQL in database.py.

Gate: ruff check/format clean, pylint 10/10, mypy and pytest still green.

### ✓ Step 5: Phase 5: PyCharm inspections and Phase 6: Docs update
Fix remaining PyCharm inspection warnings and update all documentation.

**Phase 5 - PyCharm inspections**:
- Open every Python file and fix: unused imports/locals, PEP 8, "Instance attribute defined outside __init__", "Too broad exception clause", "Shadows name from outer scope", "Unresolved attribute reference", "Method may be static", unexpected-type warnings.
- Note: cannot read PyCharm's Problems tool window directly; will note this in the report.

**Phase 6 - Docs**:
- README.md: tools table add pylint and pandas-stubs with versions from uv.lock; project tree add models.py; standard-library module list; update test count from 67 to the real number; proofread every claim.
- CHANGELOG.md: new entries under Unreleased for cache validation fix, strict typing, ruff/mypy/pylint config, removed unused code.
- docs/ARCHITECTURE.md: add models.py, database.DatabaseError.
- docs/DEVELOPMENT_NOTES.md: add cache-validation issue to the review table as fixed.
- Grep README for "67" and replace with actual count.