import logging
import sys

from PySide6.QtWidgets import QApplication

from . import analysis, app_paths, database, private_files
from .gui import STYLE, MainWindow

LOGS_DIR = app_paths.user_state_dir()

log = logging.getLogger(__name__)


def main():
    """Start the application."""
    log_path = LOGS_DIR / "cycloroute.log"
    directories = (database.DB_PATH.parent, LOGS_DIR, analysis.CACHE_PATH.parent)
    if not all(private_files.ensure_private_directory(path) for path in directories):
        sys.exit("Fatal: could not secure application data directories")
    if not private_files.ensure_private_file(log_path):
        sys.exit("Fatal: could not secure the application log")
    if not private_files.ensure_private_file(analysis.CACHE_PATH, create=False):
        sys.exit("Fatal: could not secure the route cache")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler(log_path, encoding="utf-8"),
        ],
    )

    try:
        app_paths.migrate_legacy_data()
        database.create_tables()
    except (database.DatabaseError, OSError) as exc:
        log.exception("Database creation failed")
        sys.exit(f"Fatal: could not create database tables: {exc}")

    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
