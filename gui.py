from typing import Any

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QFrame, QHBoxLayout, QVBoxLayout, QLabel,
    QLineEdit, QComboBox, QDoubleSpinBox, QPushButton, QTableWidget,
    QTableWidgetItem, QTabWidget, QMessageBox, QGraphicsDropShadowEffect, QHeaderView)
from PySide6.QtGui import QColor
from physics import SURFACE_CRR
from api_handler import geocode_fuzzy
from analysis import analyse_route
from database import insert_local_report, get_local_reports, set_report_active

# noinspection SpellCheckingInspection
STYLE = """
QMainWindow { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #dfe9f3, stop:1 #c9d6e8); }
QFrame#card { background: rgba(255,255,255,110); border: 1px solid rgba(255,255,255,170); border-radius: 20px; }
QFrame#stat { background: rgba(255,255,255,120); border-radius: 14px; }
QLabel { color: #2b3a4f; font-size: 14px; }
QLabel#title { font-size: 26px; font-weight: 600; }
QLabel#caption { color: #6b7b92; font-size: 12px; }
QLabel#value { font-size: 22px; font-weight: 600; }
QLineEdit, QComboBox, QDoubleSpinBox { background: rgba(255,255,255,150); border: 1px solid rgba(255,255,255,200);
    border-radius: 12px; padding: 8px; color: #2b3a4f; }
QComboBox QLineEdit { background: transparent; border: none; padding: 0; }
QPushButton { background: #7fa6d9; color: white; border: none; border-radius: 12px; padding: 10px; font-weight: 600; }
QPushButton:hover { background: #6f98cf; }
QTableWidget { background: transparent; border: none; gridline-color: rgba(255,255,255,150); color: #2b3a4f; }
QHeaderView { background: transparent; }
QHeaderView::section { background: transparent; border: none; padding: 6px; color: #6b7b92; }
QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 0; border: none; }
QComboBox::drop-down { border: none; width: 24px; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; }
QScrollBar::handle:vertical { background: rgba(107,123,146,120); border-radius: 5px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QTabWidget::pane { border: none; background: transparent; }
QTabBar::tab { background: rgba(255,255,255,100); color: #2b3a4f; border-radius: 12px;
    padding: 8px 20px; margin-right: 8px; margin-bottom: 10px; }
QTabBar::tab:selected { background: rgba(255,255,255,200); font-weight: 600; }
"""


def make_card():
    card = QFrame()
    card.setObjectName("card")
    shadow = QGraphicsDropShadowEffect()
    shadow.setBlurRadius(40)
    shadow.setOffset(0, 8)
    shadow.setColor(QColor(40, 60, 90, 60))
    card.setGraphicsEffect(shadow)
    return card


def make_value_label():
    value = QLabel("—")
    value.setObjectName("value")
    return value


def make_stat(name, value_label):
    box = QFrame()
    box.setObjectName("stat")
    inner = QVBoxLayout(box)
    caption = QLabel(name)
    caption.setObjectName("caption")
    inner.addWidget(caption)
    inner.addWidget(value_label)
    return box


def make_place_box(placeholder):
    box = QComboBox()
    box.setEditable(True)
    line = QLineEdit()
    line.setPlaceholderText(placeholder)
    box.setLineEdit(line)
    return box, line


class Worker(QThread):
    """Runs one slow function (network calls) off the GUI thread so the window never
    freezes. The result comes back through a signal, which Qt delivers safely on the
    GUI thread. Widgets must never be touched from inside run()."""
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, func, *args):
        super().__init__()
        self.func = func
        self.args = args

    def run(self):
        try:
            self.succeeded.emit(self.func(*self.args))
        except Exception as error:  # report any crash in the GUI instead of killing the thread silently
            self.failed.emit(str(error))


def make_read_only(table):
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CycloRoute")
        self.resize(1100, 680)
        self.reports: list[dict[str, Any]] = []
        self.workers: list[Worker] = []  # keeps running threads alive until they finish

        # analysis tab: inputs
        self.start_input, start_line = make_place_box("Start: type, then press Enter")
        start_line.returnPressed.connect(lambda: self.search_places(self.start_input))
        self.end_input, end_line = make_place_box("Destination: type, then press Enter")
        end_line.returnPressed.connect(lambda: self.search_places(self.end_input))
        self.surface_box = QComboBox()
        self.surface_box.addItems(list(SURFACE_CRR))
        self.mass_input = QDoubleSpinBox()
        self.mass_input.setRange(30, 200)
        self.mass_input.setValue(85)
        self.mass_input.setSuffix(" kg")
        self.speed_input = QDoubleSpinBox()
        self.speed_input.setRange(1, 20)
        self.speed_input.setValue(6)
        self.speed_input.setSuffix(" m/s")
        self.analyse_button = QPushButton("Analyse route")
        self.analyse_button.clicked.connect(self.on_analyse)

        # analysis tab: results
        self.distance_value = make_value_label()
        self.energy_value = make_value_label()
        self.time_value = make_value_label()
        self.affected_label = QLabel("")
        self.affected_label.setObjectName("caption")
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(
            ["Chunk", "Gradient %", "Surface", "Power W", "Time s"])
        make_read_only(self.table)
        self.table.setSelectionMode(QTableWidget.SelectionMode.NoSelection)

        # reports tab
        self.report_place, report_line = make_place_box("Place: type, then press Enter")
        report_line.returnPressed.connect(lambda: self.search_places(self.report_place))
        self.report_surface = QComboBox()
        self.report_surface.addItems(list(SURFACE_CRR))
        self.report_note = QLineEdit()
        self.report_note.setPlaceholderText("Note (e.g. flooded after rain)")
        self.add_report_button = QPushButton("Add report")
        self.add_report_button.clicked.connect(self.on_add_report)
        self.reports_table = QTableWidget(0, 4)
        self.reports_table.setHorizontalHeaderLabels(["Place", "Surface", "Status", "Note"])
        make_read_only(self.reports_table)
        self.reports_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.reports_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.toggle_button = QPushButton("Resolve / reactivate selected")
        self.toggle_button.clicked.connect(self.on_toggle_report)

        tabs = QTabWidget()
        tabs.addTab(self.build_analysis_page(), "Analysis")
        tabs.addTab(self.build_reports_page(), "Local reports")

        central = QWidget()
        root = QVBoxLayout(central)
        root.setContentsMargins(24, 14, 24, 24)
        root.addWidget(tabs)
        self.setCentralWidget(central)

        self.refresh_reports()

    # ---------- page builders ----------
    def build_analysis_page(self):
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(20)
        layout.addWidget(self.build_input_card(), 1)
        layout.addWidget(self.build_result_card(), 2)
        return page

    def build_input_card(self):
        card = make_card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)

        title = QLabel("CycloRoute")
        title.setObjectName("title")
        layout.addWidget(title)

        for widget in (self.start_input, self.end_input, self.surface_box,
                       self.mass_input, self.speed_input, self.analyse_button):
            layout.addWidget(widget)
        layout.addStretch()
        return card

    def build_result_card(self):
        card = make_card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        stats_row = QHBoxLayout()
        stats_row.addWidget(make_stat("Distance", self.distance_value))
        stats_row.addWidget(make_stat("Energy", self.energy_value))
        stats_row.addWidget(make_stat("Time", self.time_value))
        layout.addLayout(stats_row)
        layout.addWidget(self.affected_label)
        layout.addWidget(self.table)
        return card

    def build_reports_page(self):
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(20)

        form = make_card()
        form_layout = QVBoxLayout(form)
        form_layout.setContentsMargins(20, 20, 20, 20)
        form_layout.setSpacing(10)
        title = QLabel("Local reports")
        title.setObjectName("title")
        form_layout.addWidget(title)
        for widget in (self.report_place, self.report_surface,
                       self.report_note, self.add_report_button):
            form_layout.addWidget(widget)
        form_layout.addStretch()

        listing = make_card()
        listing_layout = QVBoxLayout(listing)
        listing_layout.setContentsMargins(20, 20, 20, 20)
        listing_layout.setSpacing(14)
        listing_layout.addWidget(self.reports_table)
        listing_layout.addWidget(self.toggle_button)

        layout.addWidget(form, 1)
        layout.addWidget(listing, 2)
        return page

    # ---------- actions ----------
    def run_in_background(self, func, args, on_success, on_failure):
        worker = Worker(func, *args)
        worker.succeeded.connect(on_success)
        worker.failed.connect(on_failure)
        worker.finished.connect(lambda: self.cleanup_worker(worker))
        self.workers.append(worker)
        worker.start()

    def cleanup_worker(self, worker):
        worker.wait()
        if worker in self.workers:
            self.workers.remove(worker)
        worker.deleteLater()

    def search_places(self, box):
        text = box.currentText().strip()
        if not text:
            return
        box.lineEdit().setEnabled(False)  # prevent a second search while one is running
        self.run_in_background(
            geocode_fuzzy, (text,),
            lambda candidates: self.fill_places(box, candidates),
            lambda message: self.search_failed(box, message))

    def fill_places(self, box, candidates):
        box.lineEdit().setEnabled(True)
        if not candidates:
            QMessageBox.warning(self, "Not found", "No matches. Try another spelling.")
            return
        box.clear()
        for place in candidates:
            box.addItem(place["display_name"], place)
        box.showPopup()

    def search_failed(self, box, message):
        box.lineEdit().setEnabled(True)
        QMessageBox.warning(self, "Search failed", message)

    def on_analyse(self):
        start = self.start_input.currentData()
        end = self.end_input.currentData()
        if start is None or end is None:
            QMessageBox.warning(self, "Missing input",
                                "Type each place, press Enter, then pick from the list.")
            return

        self.analyse_button.setEnabled(False)
        self.analyse_button.setText("Analysing...")
        self.run_in_background(
            analyse_route,
            (start, end, self.mass_input.value(), self.speed_input.value(),
             self.surface_box.currentText()),
            self.analysis_finished, self.analysis_crashed)

    def analysis_finished(self, outcome):
        summary, error = outcome  # analyse_route returns (summary, error)
        self.analyse_button.setEnabled(True)
        self.analyse_button.setText("Analyse route")
        if error:
            QMessageBox.warning(self, "Analysis failed", error)
            return
        self.show_results(summary)

    def analysis_crashed(self, message):
        self.analyse_button.setEnabled(True)
        self.analyse_button.setText("Analyse route")
        QMessageBox.critical(self, "Unexpected error", message)

    def show_results(self, summary: dict[str, Any]):
        self.distance_value.setText(f"{summary['distance'] / 1000:.1f} km")
        self.energy_value.setText(f"{summary['energy'] / 1000:.0f} kJ")
        self.time_value.setText(f"{summary['time'] / 60:.0f} min")

        affected = summary["affected"]
        if affected:
            self.affected_label.setText(f"{affected} chunk(s) changed by local reports")
        else:
            self.affected_label.setText("")

        results = summary["results"]
        self.table.setRowCount(len(results))
        for row, r in enumerate(results):
            power = r["energy"] / r["time"]
            values = [row + 1, f"{r['gradient']:.1f}", r["surface"],
                      f"{power:.0f}", f"{r['time']:.0f}"]
            for col, value in enumerate(values):
                self.table.setItem(row, col, QTableWidgetItem(str(value)))

    def on_add_report(self):
        place = self.report_place.currentData()
        if place is None:
            QMessageBox.warning(self, "Missing place",
                                "Type the place, press Enter, then pick from the list.")
            return
        label = place["display_name"].split(",")[0]
        insert_local_report(label, place["lat"], place["lon"],
                            self.report_surface.currentText(),
                            self.report_note.text().strip())
        self.report_note.clear()
        self.refresh_reports()

    def on_toggle_report(self):
        row = self.reports_table.currentRow()
        if row < 0:
            QMessageBox.warning(self, "No selection", "Click a report in the list first.")
            return
        report = self.reports[row]
        new_state = 0 if report["is_active"] else 1
        set_report_active(report["id"], new_state)
        self.refresh_reports()

    def refresh_reports(self):
        self.reports = get_local_reports()
        self.reports_table.setRowCount(len(self.reports))
        for row, report in enumerate(self.reports):
            status = "Active" if report["is_active"] else "Resolved"
            values = [report["label"], report["surface"], status, report["note"] or ""]
            for col, value in enumerate(values):
                self.reports_table.setItem(row, col, QTableWidgetItem(str(value)))

    def closeEvent(self, event):
        for worker in list(self.workers):  # let running network calls finish before exit
            worker.wait()
        super().closeEvent(event)
