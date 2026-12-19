# Development notes

## Set up

CycloRoute requires Python 3.13 or newer. With `uv` installed, create the environment and install development dependencies with:

```bash
uv sync --dev
```

Run the application with `uv run cycloroute` or `uv run main.py`. Run tests with `uv run pytest`.

## Architecture

- `cycloroute.physics` contains pure geometry and force calculations; it does not make network or database calls.
- `cycloroute.api` isolates external HTTP services and their fallbacks.
- `cycloroute.analysis` creates roughly 500 m chunks, applies local reports, and combines elevation, wind, and physics.
- `cycloroute.ranking` compares routes with equal weights for time and energy.
- `cycloroute.database` persists analyses and reports in a local SQLite database.
- `cycloroute.gui` uses a worker thread for network-backed analysis so the window remains responsive.

## Data and services

Routing depends on public OpenStreetMap community services and current elevation/weather endpoints; these may rate-limit or be temporarily unavailable. The GUI surfaces network failures and uses calm wind when weather data cannot be retrieved. No API credentials are stored by the application.

## Testing

Tests are designed to run offline: HTTP calls are mocked, the Qt GUI uses the offscreen platform, and databases use temporary directories. The `pandas` CSV exporter includes a standard-library fallback if pandas cannot be imported.