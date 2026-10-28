import sys

from PySide6.QtWidgets import QApplication

from database import create_tables
from gui import MainWindow, STYLE


def main():
    create_tables()  # make sure the data folder and all tables exist before the GUI uses them
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
