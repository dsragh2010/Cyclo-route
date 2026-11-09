# Changelog

All notable changes to CycloRoute.

## [Unreleased]

### Added

- `models.py`: shared type aliases and TypedDicts (Point, Wind, Chunk, Place, LogRow, Totals, AnalysisResult)
- `database.DatabaseError`: alias for `sqlite3.Error` so callers import only `database`, not `sqlite3`
- `pylint` and `pandas-stubs` as dev dependencies
- Strict `ruff` (all rules), `mypy --strict`, and `pylint` configuration in `pyproject.toml`
- `_chunks_from_cache()` helper in `analysis.py` with full cache-entry validation
- `_table_text()` helper in `gui.py` for safe table cell reading
- `_ignore_progress()` function in `analysis.py` to replace lambdas with unused args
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
- `pyproject.toml`: strict `ruff` (all rules), `mypy --strict`, and `pylint` configuration
- `pyproject.toml`: `[project.scripts]` removed (no `[build-system]` to install entry point)
- `analysis.resolve_place()`: docstring extended to explain GUI vs script/test usage
- `database.insert_segment()`: parameter `bearing` renamed to `bearing_deg` for clarity
- `analysis.fill_missing()`: now returns a tuple `(filled_values, count_filled)` so the caller can warn the user
- `gui.on_analyse()`: validates that start ≠ end by coordinates and requires dropdown-chosen places
- All DB calls in `gui.py` now guarded with try/except and friendly dialogs
- `main.py`: logging uses module logger instead of root logger
- `config.KNOWLEDGE_KINDS`: properly typed with `TypedDict`
- `analysis.analyse_route()`: `progress`, `use_cache`, `bias` are now keyword-only parameters
- `database.set_local_knowledge_active()`: `is_active` is now keyword-only
- `gui.make_item()`: `numeric` is now keyword-only
- `database.export_logs_csv()`: `import pandas` moved to top of module
- README: test count is 67; platform badges reduced to Oracle Linux 10.2
- `.python-version` file created with `3.15` to pin the development Python version

### Fixed
- Zero-length chunk guard in `add_gradients()` (prevents division by zero)
- Missing elevation points now produce a visible warning to the user
- Wind direction flip (meteorological "blowing FROM" → physics "blowing TOWARDS")
- Route cache corruption handling: `_chunks_from_cache()` validates entries and returns None for any malformed data
- `gui.py` table cell reads use `_table_text()` helper to handle missing items safely
- `gui.py` `refresh_knowledge()` uses explicit two-step lookup for `KNOWLEDGE_KINDS`
- `main.py` uses `log.exception()` instead of `log.error()` for database creation failures
- `database.py` insert functions raise `RuntimeError` if `lastrowid` is None
- Import sorting across all modules (ruff I001)
- Mutable class attribute `RESULT_HEADERS` → immutable tuple (ruff RUF012)
- Blind exception catches documented with noqa comments
- `_load_route_data()` return type normalized: always `(chunks, warnings)` tuple
- Cache now preserves elevation fill count across cache hits
- `assert` removed from `api_handler._get_json()`
- `gui.py` passes `mypy` with zero errors (Sequence[str], QLineEdit None guard)
- History reload reads `(route_id, logged_at)` from cell data instead of re-querying DB
### Removed
- `config.DATA_DIR_NAME` and `config.LOGS_DIR_NAME` (unused constants)
- `analysis.clear_cache()` (unused function)

### Documentation
- Created `docs/ARCHITECTURE.md`: module responsibilities, data flow, ER diagram
- Created `docs/DEVELOPMENT_NOTES.md`: bugs found and fixed, design decisions
- Created `CHANGELOG.md`
- Updated `README.md`: test count to 67, pytest in dev tools, API budget wording, project tree
- Updated `docs/DEVELOPMENT_NOTES.md`: tables rebuilt with correct items, bearing doubt noted
- Updated `CHANGELOG.md`: test count to 67, all changes from final polishing pass
