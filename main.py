"""Compatibility launcher for ``python main.py`` and ``uv run main.py``."""

from cycloroute.main import main


if __name__ == "__main__":
    raise SystemExit(main())