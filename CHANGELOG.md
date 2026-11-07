# Changelog

All notable changes to CycloRoute.

## [Unreleased]

### Added
- History reload feature: select a past run in the History tab and press "Reload selected run" to see its full chunk-by-chunk breakdown
- `config.py`: named constants for all magic numbers (API URLs, timeouts, batch sizes, chunk size, GUI defaults)
- `database.get_segment_logs_for_run()`: fetch all chunks for a specific past analysis run
- Logging to `logs/cycloroute.log` (gitignored)
- `.gitignore` for Python, IDE, database, cache, and log files
- Type hints on all public functions
- Docstrings on all public database functions
- `ruff` and `mypy` as dev dependencies for linting and type-checking
- `pytest-cov` as a dev dependency for coverage reporting
- `test_cache_preserves_elevation_warning`: verifies cached runs re-emit the elevation fill warning
- `test_history_reload_with_two_routes`: verifies two different routes reload correctly from history
- `test_surface_options_all_in_crr`: verifies every surface option has a Crr value

### Changed
- Test count increased from 64 to 67
- `analysis._load_route_data()`: always returns `(chunks, warnings)` tuple; removed `isinstance` check in `analyse_route`
- `analysis._load_route_data()`: cache stores `"filled"` count; on cache hit the same elevation warning is re-emitted
- `api_handler._get_json()`: removed `assert`; type annotation changed to `Response` (loop always assigns)
- `gui.make_table()`: signature now accepts `Sequence[str]` instead of `list`
- `gui.refresh_history()`: stores `(route_id, logged_at)` on first cell via `Qt.UserRole`; `on_reload_history` reads from there
- `gui.PlaceSelector`: replaced `assert` with `if line_edit is None: raise RuntimeError(...)`
- `pyproject.toml`: `[tool.mypy]` section added with `pandas` `ignore_missing_imports`
- `pyproject.toml`: `[project.scripts]` removed (no `[build-system]` to install entry point)
- Added `test_surface_options_all_in_crr` to verify all surface options have Crr values
- `analysis.resolve_place()`: docstring extended to explain GUI vs script/test usage
- `database.insert_segment()`: parameter `bearing` renamed to `bearing_deg` to avoid shadowing `physics.bearing()`
- `analysis.fill_missing()`: now returns a tuple `(filled_values, count_filled)` so the caller can warn the user
- `analysis._load_route_data()`: cache read is now KeyError-safe; corrupted entries fall through to re-fetch
- `gui.on_analyse()`: validates that start ≠ end by coordinates and requires dropdown-chosen places
- All DB calls in `gui.py` now guarded with try/except and friendly dialogs
- `main.py`: logging uses module logger instead of root logger
- `api_handler._get_json()`: proper type annotation for response variable
- `config.KNOWLEDGE_KINDS`: properly typed with `TypedDict`
- README: updated test count to 64, removed Debian/Fedora badges (Oracle Linux 10.2 only)

### Fixed
- Zero-length chunk guard in `add_gradients()` (prevents division by zero)
- Missing elevation points now produce a visible warning to the user
- Wind direction flip (meteorological "blowing FROM" → physics "blowing TOWARDS")
- Route cache corruption handling
- Import sorting across all modules (ruff I001)
- Mutable class attribute `RESULT_HEADERS` → immutable tuple (ruff RUF012)
- Unused variable in `_get_run_at_row()` (ruff F841)
- Blind exception catches documented with noqa comments
- `_load_route_data()` return type normalized: always `(chunks, warnings)` tuple
- Cache now preserves elevation fill count across cache hits
- `assert` removed from `_get_json()` in api_handler.py
- `gui.py` passes `mypy` with zero errors (Sequence[str], QLineEdit None guard)
- History reload reads `(route_id, logged_at)` from cell data instead of re-querying DB

### Documentation
- Created `docs/ARCHITECTURE.md`: module responsibilities, data flow, ER diagram
- Created `docs/DEVELOPMENT_NOTES.md`: bugs found and fixed, design decisions
- Created `CHANGELOG.md`
- Updated `README.md`: test count to 67, pytest in dev tools, API budget wording, project tree
- Updated `docs/DEVELOPMENT_NOTES.md`: tables rebuilt with correct items, bearing doubt noted
- Updated `CHANGELOG.md`: test count to 67, all changes from final polishing pass
