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

### Changed
- Test count increased from 62 to 64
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

### Documentation
- Created `docs/ARCHITECTURE.md`: module responsibilities, data flow, ER diagram
- Created `docs/DEVELOPMENT_NOTES.md`: bugs found and fixed, design decisions
- Created `CHANGELOG.md`
- Updated `README.md`: test count, Oracle Linux-only platform badge
