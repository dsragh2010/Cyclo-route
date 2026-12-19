"""Application entry point."""

from __future__ import annotations

import logging
import sys

from PySide6.QtWidgets import QApplication

from cycloroute.database import Database
from cycloroute.gui import MainWindow
from cycloroute.paths import get_paths
from cycloroute.security import secure_file


def main() -> int:
    paths = get_paths()
    secure_file(paths.log_file, create=True)
    logging.basicConfig(
        filename=paths.log_file,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    database = Database(paths.database)
    app = QApplication(sys.argv)
    app.setApplicationName("CycloRoute")
    app.setOrganizationName("CycloRoute")
    window = MainWindow(database)
    window.show()
    try:
        return app.exec()
    except Exception:
        logging.exception("Application stopped unexpectedly")
        raise


if __name__ == "__main__":
    raise SystemExit(main())