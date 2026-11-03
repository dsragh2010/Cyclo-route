"""Starts the app and wires the modules together. Nothing else lives here."""

import logging
import sys

from PySide6.QtWidgets import QApplication

import database
from gui import STYLE, MainWindow


def main() -> int:
    database.DATA_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(database.DATA_DIR / "cycloroute.log", encoding="utf-8"),
        ],
    )
    database.create_tables()

    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":  # only run when started directly, never when imported
    sys.exit(main())
