"""Starts the app and wires the modules together. Nothing else lives here."""

import logging
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

import database
from gui import STYLE, MainWindow

LOGS_DIR = Path(__file__).resolve().parent / "logs"


log = logging.getLogger(__name__)


def main() -> int:
    """Entry point: create the database, apply styles, and show the window."""
    database.DATA_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(LOGS_DIR / "cycloroute.log", encoding="utf-8"),
        ],
    )
    try:
        database.create_tables()
    except (database.DatabaseError, OSError) as exc:
        log.exception("Database creation failed")
        sys.exit(f"Fatal: could not create database tables: {exc}")

    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":  # only run when started directly, never when imported
    sys.exit(main())
