import logging

from PySide6.QtCore import QPointF, Qt, QThread, Signal
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDockWidget,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from . import config, database
from .analysis import analyse_alternatives, analyse_route
from .api_handler import (
    ApiError,
    NoInternetError,
    PlaceNotFoundError,
    RateLimitError,
    search_places,
)
from .map_view import RouteMapView
from .physics import SURFACE_OPTIONS
from .ranking import rank_routes

log = logging.getLogger(__name__)
_default_analyse_route = analyse_route

STYLE = """
QMainWindow {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
        stop:0 #141a27, stop:0.55 #1a2336, stop:1 #16282f);
}
QWidget { color: #dde5f0; font-size: 13px; }
QTabWidget::pane { border: none; }
QTabBar::tab {
    background: rgba(255, 255, 255, 14); color: #9fb0c8;
    padding: 8px 20px; margin-right: 6px; border-radius: 12px;
}
QTabBar::tab:selected { background: rgba(130, 170, 220, 50); color: #f0f5ff; }
QFrame#card {
    background: rgba(255, 255, 255, 16);
    border: 1px solid rgba(255, 255, 255, 30);
    border-radius: 18px;
}
QLabel { background: transparent; }
QLabel#heading { font-size: 15px; font-weight: 600; color: #e8f0ff; }
QLabel#tileTitle { color: #8fa3bf; font-size: 12px; }
QLabel#tileValue { font-size: 22px; font-weight: 600; color: #cfe3ff; }
QLabel#warning { color: #e3c79a; }
QLabel#hint { color: #8fa3bf; }
QLineEdit, QComboBox, QDoubleSpinBox {
    background: rgba(255, 255, 255, 18);
    border: 1px solid rgba(255, 255, 255, 38);
    border-radius: 10px; padding: 6px 10px;
    selection-background-color: #4f719f;
}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus { border: 1px solid #7fa6d9; }
QComboBox::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView {
    background: #1d2639; border: 1px solid rgba(255, 255, 255, 40);
    selection-background-color: #3b5782; outline: none;
}
QPushButton {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #4a6b99, stop:1 #3f7f86);
    border: 1px solid rgba(255, 255, 255, 45); border-radius: 12px;
    padding: 8px 18px; color: #f2f7ff; font-weight: 600;
}
QPushButton:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #557aab, stop:1 #4a8f97);
}
QPushButton:pressed { background: #3a5a82; }
QPushButton:disabled { background: rgba(255, 255, 255, 12); color: #6f7d94; border: 1px solid rgba(255, 255, 255, 18); }
QPushButton#ghost { background: rgba(255, 255, 255, 18); }
QPushButton#ghost:hover { background: rgba(255, 255, 255, 30); }
QCheckBox { spacing: 8px; }
QTableWidget {
    background: transparent; border: none;
    gridline-color: rgba(255, 255, 255, 16);
    alternate-background-color: rgba(255, 255, 255, 8);
    selection-background-color: rgba(120, 160, 220, 70);
}
QHeaderView { background: transparent; }
QHeaderView::section {
    background: rgba(255, 255, 255, 20); color: #a9b9d0;
    border: none; padding: 6px; font-weight: 600;
}
QTableCornerButton::section { background: transparent; border: none; }
QScrollBar:vertical { background: transparent; width: 10px; }
QScrollBar::handle:vertical { background: rgba(255, 255, 255, 40); border-radius: 5px; min-height: 24px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QStatusBar { color: #9fb0c8; }
"""


def pretty(key):
    return key.replace("_", " ").capitalize()


def format_duration(seconds):
    minutes = round(seconds / 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours} h {minutes:02d} min" if hours else f"{minutes} min"


def make_item(text, *, numeric=False):
    item = QTableWidgetItem(text)
    if numeric:
        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return item


def make_table(headers):
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setAlternatingRowColors(True)
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
    return table


def describe_error(error):
    text = str(error)
    if isinstance(error, RateLimitError):
        advice = "The free servers allow only a few requests per minute. Wait about a minute, then try again."
        return "Rate limit reached", f"{text}\n\n{advice}"
    if isinstance(error, NoInternetError):
        return "No internet connection", f"{text}\n\nCheck your connection, then try again."
    if isinstance(error, PlaceNotFoundError):
        return "Place not found", text
    if isinstance(error, ApiError):
        return "Online service problem", text
    return "Check your input", text


class TaskThread(QThread):
    progress = Signal(str)
    result = Signal(object)
    error = Signal(str, str)

    def __init__(self, job):
        super().__init__()
        self._job = job

    def run(self):
        try:
            outcome = self._job(self.progress.emit)
        except (ApiError, ValueError) as exc:
            title, message = describe_error(exc)
            self.error.emit(title, message)
        except Exception as exc:
            log.exception("Unexpected error in background task")
            self.error.emit("Unexpected error", f"Unexpected error: {exc}")
        else:
            self.result.emit(outcome)


class StatTile(QFrame):
    def __init__(self, title):
        super().__init__()
        self.value: QLabel
        self._init_ui(title)

    def _init_ui(self, title):
        self.setObjectName("card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(2)
        caption = QLabel(title)
        caption.setObjectName("tileTitle")
        self.value = QLabel("-")
        self.value.setObjectName("tileValue")
        layout.addWidget(caption)
        layout.addWidget(self.value)

    def set_value(self, text):
        self.value.setText(text)


class ProfileWidget(QWidget):
    def __init__(self):
        super().__init__()
        self._points = []
        self.setMinimumHeight(120)

    def set_profile(self, points):
        self._points = points
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setClipRect(event.rect())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        area = self.rect().adjusted(14, 14, -14, -22)

        if len(self._points) < 2:
            painter.setPen(QColor("#8fa3bf"))
            painter.drawText(
                self.rect(), Qt.AlignmentFlag.AlignCenter, "The elevation profile appears here after an analysis"
            )
            return

        x_max = max(p[0] for p in self._points) or 1.0
        y_min = min(p[1] for p in self._points)
        y_max = max(p[1] for p in self._points)
        span = max(y_max - y_min, 10.0)

        def to_pixel(distance_m, elevation_m):
            x = area.left() + distance_m / x_max * area.width()
            y = area.bottom() - (elevation_m - y_min) / span * area.height()
            return QPointF(x, y)

        line = QPainterPath(to_pixel(*self._points[0]))
        for distance, elevation in self._points[1:]:
            line.lineTo(to_pixel(distance, elevation))

        fill = QPainterPath(line)
        fill.lineTo(QPointF(area.right(), area.bottom()))
        fill.lineTo(QPointF(area.left(), area.bottom()))
        fill.closeSubpath()
        shade = QLinearGradient(0, area.top(), 0, area.bottom())
        shade.setColorAt(0, QColor(110, 160, 220, 110))
        shade.setColorAt(1, QColor(110, 160, 220, 10))
        painter.fillPath(fill, QBrush(shade))

        painter.setPen(QPen(QColor("#8fb8e8"), 2))
        painter.drawPath(line)

        painter.setPen(QColor("#8fa3bf"))
        label_row = self.rect().adjusted(14, 0, -14, -4)
        painter.drawText(label_row, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom, f"low {y_min:.0f} m")
        painter.drawText(
            label_row,
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom,
            f"high {y_max:.0f} m  |  {x_max / 1000:.1f} km",
        )


class PlaceSelector(QWidget):
    def __init__(self, placeholder, run_task, get_bias, set_status):
        super().__init__()
        self._run_task = run_task
        self._get_bias = get_bias
        self._set_status = set_status
        self._busy = False
        self.combo: QComboBox
        self.button: QPushButton
        self._init_ui(placeholder)

    def _init_ui(self, placeholder):
        self.combo = QComboBox()
        self.combo.setEditable(True)
        self.combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        line_edit = self.combo.lineEdit()
        if line_edit is None:
            raise RuntimeError("editable QComboBox has no line edit")
        line_edit.setPlaceholderText(placeholder)
        line_edit.returnPressed.connect(self.search)
        self.button = QPushButton("Find")
        self.button.setObjectName("ghost")
        self.button.clicked.connect(self.search)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.combo, 1)
        layout.addWidget(self.button)

    def value(self):
        text = self.combo.currentText().strip()
        index = self.combo.currentIndex()
        if index >= 0 and self.combo.itemText(index) == text:
            data = self.combo.itemData(index)
            if isinstance(data, dict):
                return data
        return text

    def set_place(self, place):
        self.combo.clear()
        self.combo.addItem(str(place["display_name"]), place)
        self.combo.setCurrentIndex(0)

    def clear(self):
        self.combo.clear()

    def search(self):
        text = self.combo.currentText().strip()
        if len(text) < 2 or self._busy:
            return
        self._busy = True
        self.button.setEnabled(False)
        self._set_status(f"Searching for '{text}'...")
        bias = self._get_bias()
        self._run_task(lambda _progress: search_places(text, bias=bias), self._fill, self._failed)

    def _fill(self, places):
        self._busy = False
        self.button.setEnabled(True)
        self.combo.clear()
        for place in places:
            self.combo.addItem(str(place["display_name"]), place)
        self.combo.setCurrentIndex(0)
        self._set_status(f"{len(places)} match(es) found. Pick the right one from the list.")
        if len(places) > 1:
            self.combo.showPopup()

    def _failed(self, title, message):
        self._busy = False
        self.button.setEnabled(True)
        self._set_status(message)
        QMessageBox.warning(self, title, message)


class MainWindow(QMainWindow):
    RESULT_HEADERS = (
        "#",
        "Length (m)",
        "Gradient (%)",
        "Surface",
        "Wind (m/s)",
        "Speed (km/h)",
        "Power (W)",
        "Time (s)",
        "Local knowledge",
    )

    def __init__(self):
        super().__init__()
        self.setWindowTitle("CycloRoute")
        self.resize(1120, 860)
        self._threads = []
        self._bias = None
        self._last_result = None
        self._ranked_results = []

        self.tabs = QTabWidget()
        self.setCentralWidget(self.tabs)
        self.tabs.addTab(self._build_analyse_tab(), "Analyse")
        self.tabs.addTab(self._build_knowledge_tab(), "Local knowledge")
        self.tabs.addTab(self._build_history_tab(), "History")
        self.tabs.currentChanged.connect(self.on_tab_changed)

        self.map_view = RouteMapView()
        self.map_dock = QDockWidget("Route map", self)
        self.map_dock.setObjectName("routeMapDock")
        self.map_dock.setMinimumWidth(300)
        self.map_dock.setWidget(self.map_view)
        self.addDockWidget(Qt.DockWidgetArea.LeftDockWidgetArea, self.map_dock)
        self.resizeDocks([self.map_dock], [360], Qt.Orientation.Horizontal)
        self.menuBar().addMenu("View").addAction(self.map_dock.toggleViewAction())
        self.statusBar().showMessage("Ready. Type a start and a destination, then press Enter to find them.")

        self.refresh_knowledge()
        self.refresh_history()

    @staticmethod
    def _card():
        card = QFrame()
        card.setObjectName("card")
        return card

    def _tab_skeleton(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(14)
        card = self._card()
        grid = QGridLayout(card)
        grid.setContentsMargins(18, 16, 18, 16)
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        return page, layout, card, grid

    @staticmethod
    def _heading(text):
        label = QLabel(text)
        label.setObjectName("heading")
        return label

    def on_status(self, message):
        self.statusBar().showMessage(message)

    def get_bias(self):
        return self._bias

    def show_error(self, title, message):
        QMessageBox.warning(self, title, message)

    def run_task(self, job, on_result, on_error):
        self._threads = [t for t in self._threads if t.isRunning()]
        thread = TaskThread(job)
        thread.progress.connect(self.on_status)
        thread.result.connect(on_result)
        thread.error.connect(on_error)
        self._threads.append(thread)
        thread.start()

    def closeEvent(self, event):
        if any(t.isRunning() for t in self._threads):
            self.statusBar().showMessage("A task is still running. Please wait a moment, then close the window.")
            event.ignore()
            return
        super().closeEvent(event)

    def _build_analyse_tab(self):
        page, layout, card, grid = self._tab_skeleton()

        self.start_input = PlaceSelector(
            "Start: type a place, press Enter", self.run_task, self.get_bias, self.on_status
        )
        self.end_input = PlaceSelector(
            "Destination: type a place, press Enter", self.run_task, self.get_bias, self.on_status
        )

        self.surface_box = QComboBox()
        for key in SURFACE_OPTIONS:
            self.surface_box.addItem(pretty(key), key)

        self.mass_spin = QDoubleSpinBox()
        self.mass_spin.setRange(config.MASS_MIN_KG, config.MASS_MAX_KG)
        self.mass_spin.setDecimals(1)
        self.mass_spin.setValue(config.DEFAULT_MASS_KG)
        self.mass_spin.setSuffix(" kg")

        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setRange(config.SPEED_MIN_KMH, config.SPEED_MAX_KMH)
        self.speed_spin.setDecimals(1)
        self.speed_spin.setValue(config.DEFAULT_SPEED_KMH)
        self.speed_spin.setSuffix(" km/h")

        self.cache_box = QCheckBox("Reuse saved route data (faster, avoids rate limits)")
        self.cache_box.setChecked(True)

        self.analyse_button = QPushButton("Analyse route")
        self.analyse_button.clicked.connect(self.on_analyse)

        grid.addWidget(self._heading("Plan a ride"), 0, 0, 1, 4)
        grid.addWidget(QLabel("From"), 1, 0)
        grid.addWidget(self.start_input, 1, 1, 1, 3)
        grid.addWidget(QLabel("To"), 2, 0)
        grid.addWidget(self.end_input, 2, 1, 1, 3)
        grid.addWidget(QLabel("Road surface"), 3, 0)
        grid.addWidget(self.surface_box, 3, 1)
        grid.addWidget(QLabel("Rider and bike"), 3, 2)
        grid.addWidget(self.mass_spin, 3, 3)
        grid.addWidget(QLabel("Riding speed"), 4, 0)
        grid.addWidget(self.speed_spin, 4, 1)
        grid.addWidget(self.cache_box, 4, 2, 1, 2)
        grid.addWidget(self.analyse_button, 5, 3)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        layout.addWidget(card)

        tiles = QHBoxLayout()
        self.tile_distance = StatTile("Distance")
        self.tile_energy = StatTile("Pedalling energy")
        self.tile_time = StatTile("Riding time")
        self.tile_power = StatTile("Average power")
        self.tile_climb = StatTile("Total climb")
        for tile in (self.tile_distance, self.tile_energy, self.tile_time, self.tile_power, self.tile_climb):
            tiles.addWidget(tile)
        layout.addLayout(tiles)

        self.warning_label = QLabel("")
        self.warning_label.setObjectName("warning")
        self.warning_label.setWordWrap(True)
        self.warning_label.setVisible(False)
        layout.addWidget(self.warning_label)

        self.comparison_table = make_table(
            ("Rank", "Route", "Distance (km)", "Time (min)", "Energy (kJ)", "Climb (m)", "Why")
        )
        self.comparison_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.comparison_table.horizontalHeader().setSectionResizeMode(6, QHeaderView.ResizeMode.Stretch)
        self.comparison_table.setMinimumHeight(100)
        self.comparison_table.setMaximumHeight(180)
        self.comparison_table.itemSelectionChanged.connect(self.on_route_selected)
        layout.addWidget(self.comparison_table)

        self.profile = ProfileWidget()
        layout.addWidget(self.profile)

        self.table = make_table(self.RESULT_HEADERS)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setMinimumHeight(220)
        self.table.itemSelectionChanged.connect(self.on_chunk_selected)
        layout.addWidget(self.table, 1)

        bottom = QHBoxLayout()
        hint = QLabel("Select a row, then report a problem on that stretch of road.")
        hint.setObjectName("hint")
        self.report_button = QPushButton("Report issue on selected chunk")
        self.report_button.setObjectName("ghost")
        self.report_button.clicked.connect(self.on_report_chunk)
        bottom.addWidget(hint)
        bottom.addStretch(1)
        bottom.addWidget(self.report_button)
        layout.addLayout(bottom)
        return page

    def on_analyse(self):
        if not self.analyse_button.isEnabled():
            return
        start = self.start_input.value()
        end = self.end_input.value()
        if not start or not end:
            self.show_error("Missing place", "Please enter a start and a destination.")
            return
        if not isinstance(start, dict):
            self.show_error("Start not chosen", "Press Find and pick the start place from the list.")
            return
        if not isinstance(end, dict):
            self.show_error("Destination not chosen", "Press Find and pick the destination from the list.")
            return
        if start["lat"] == end["lat"] and start["lon"] == end["lon"]:
            self.show_error("Same place", "Start and destination must be different places.")
            return

        mass = self.mass_spin.value()
        v_bike = self.speed_spin.value() / 3.6
        surface = self.surface_box.currentData()
        use_cache = self.cache_box.isChecked()
        bias = self._bias

        self.analyse_button.setEnabled(False)
        self.warning_label.setVisible(False)

        def job(progress):
            if analyse_route is not _default_analyse_route:
                result = analyse_route(
                    start,
                    end,
                    mass,
                    v_bike,
                    surface,
                    progress=progress,
                    use_cache=use_cache,
                    bias=bias,
                )
                totals = result["totals"]
                comparison_result = dict(result)
                comparison_result.update(
                    {
                        "route_name": f"{result['start']['display_name']} to {result['end']['display_name']}",
                        "distance_m": totals["distance_m"],
                        "time_s": totals["time_s"],
                        "energy_j": totals["energy_j"],
                        "total_climb_m": totals["climb_m"],
                    }
                )
                return rank_routes([comparison_result])
            candidates = analyse_alternatives(
                start,
                end,
                mass,
                v_bike,
                surface,
                progress=progress,
                use_cache=use_cache,
                bias=bias,
            )
            return rank_routes(candidates)

        self.run_task(job, self.on_analysis_done, self.on_analysis_failed)

    def on_analysis_done(self, result):
        self.analyse_button.setEnabled(True)
        self._ranked_results = result
        self.comparison_table.setRowCount(len(result))
        for row, route in enumerate(result):
            cells = (
                str(route["rank"]),
                str(route["route_name"]),
                f"{route['distance_m'] / 1000:.1f}",
                f"{route['time_s'] / 60:.1f}",
                f"{route['energy_j'] / 1000:.1f}",
                f"{route['total_climb_m']:.0f}",
                str(route["reason"]),
            )
            for column, text in enumerate(cells):
                self.comparison_table.setItem(row, column, make_item(text, numeric=column in (0, 2, 3, 4, 5)))
        if result:
            self.comparison_table.selectRow(0)
            self.on_route_selected()
            self._bias = (result[0]["start"]["lat"], result[0]["start"]["lon"])
        else:
            self._last_result = None
            self.map_view.set_route(None)
        self.refresh_history()
        if result:
            self.on_status(f"Done: {len(result)} route(s) compared; rank 1 has {len(result[0]['chunks'])} chunks.")

    def on_analysis_failed(self, title, message):
        self.analyse_button.setEnabled(True)
        self.on_status("Analysis failed.")
        self.show_error(title, message)

    def show_results(self, result):
        totals = result["totals"]
        self.tile_distance.set_value(f"{totals['distance_m'] / 1000:.1f} km")
        self.tile_energy.set_value(f"{totals['energy_j'] / 1000:.0f} kJ")
        self.tile_time.set_value(format_duration(totals["time_s"]))
        self.tile_power.set_value(f"{totals['avg_power_w']:.0f} W")
        self.tile_climb.set_value(f"{totals['climb_m']:.0f} m")
        self.profile.set_profile(result["profile"])

        if result["warnings"]:
            self.warning_label.setText("\n".join(result["warnings"]))
            self.warning_label.setVisible(True)
        else:
            self.warning_label.setVisible(False)

        self.table.clearSelection()
        chunks = result["chunks"]
        self.table.setRowCount(len(chunks))
        highlight = QColor(220, 180, 110, 45)
        for row, chunk in enumerate(chunks):
            cells = [
                (str(row + 1), True),
                (f"{chunk['length']:.0f}", True),
                (f"{chunk['gradient']:+.1f}", True),
                (pretty(chunk["surface"]), False),
                (f"{chunk['wind_speed']:.1f}", True),
                (f"{chunk['v_bike'] * 3.6:.1f}", True),
                (f"{chunk['power']:.0f}", True),
                (f"{chunk['time_s']:.0f}", True),
                (", ".join(chunk["notes"]), False),
            ]
            for column, (text, numeric) in enumerate(cells):
                item = make_item(text, numeric=numeric)
                if chunk["notes"]:
                    item.setBackground(highlight)
                self.table.setItem(row, column, item)
        self.map_view.set_route(result)

    def on_route_selected(self):
        """Refresh the result tiles and chunk table for the selected ranked route."""
        rows = self.comparison_table.selectionModel().selectedRows()
        if not rows:
            self._last_result = None
            self.map_view.set_route(None)
            return
        index = rows[0].row()
        if index >= len(self._ranked_results):
            self._last_result = None
            self.map_view.set_route(None)
            return
        self._last_result = self._ranked_results[index]
        self.show_results(self._last_result)

    def on_chunk_selected(self):
        if self._last_result is None:
            self.map_view.set_route(None)
            return
        rows = self.table.selectionModel().selectedRows()
        selected_index = rows[0].row() if rows else None
        self.map_view.set_route(self._last_result, selected_index)

    def on_report_chunk(self):
        rows = self.table.selectionModel().selectedRows()
        if not rows or self._last_result is None:
            self.on_status("Select a row in the table first.")
            return
        number = rows[0].row()
        chunk = self._last_result["chunks"][number]
        self.kn_place.set_place(
            {
                "display_name": f"Chunk {number + 1} ({chunk['lat']:.4f}, {chunk['lon']:.4f})",
                "lat": chunk["lat"],
                "lon": chunk["lon"],
            }
        )
        self.tabs.setCurrentIndex(1)
        self.kn_note.setFocus()
        self.on_status("Describe the problem, then save the report.")

    def _build_knowledge_tab(self):
        page, layout, card, grid = self._tab_skeleton()

        self.kn_place = PlaceSelector(
            "Where? Search a place, or use 'Report issue' on the Analyse tab",
            self.run_task,
            self.get_bias,
            self.on_status,
        )
        self.kn_kind = QComboBox()
        for key, effect in config.KNOWLEDGE_KINDS.items():
            self.kn_kind.addItem(str(effect["label"]), key)
        self.kn_radius = QDoubleSpinBox()
        self.kn_radius.setRange(50, 5000)
        self.kn_radius.setDecimals(0)
        self.kn_radius.setValue(config.DEFAULT_KNOWLEDGE_RADIUS_M)
        self.kn_radius.setSuffix(" m")
        self.kn_note = QLineEdit()
        self.kn_note.setPlaceholderText("What is the problem? e.g. knee-deep water after rain")
        save = QPushButton("Save report")
        save.clicked.connect(self.on_save_knowledge)

        grid.addWidget(self._heading("Tell CycloRoute about a road"), 0, 0, 1, 4)
        grid.addWidget(QLabel("Place"), 1, 0)
        grid.addWidget(self.kn_place, 1, 1, 1, 3)
        grid.addWidget(QLabel("Problem"), 2, 0)
        grid.addWidget(self.kn_kind, 2, 1)
        grid.addWidget(QLabel("Affects within"), 2, 2)
        grid.addWidget(self.kn_radius, 2, 3)
        grid.addWidget(QLabel("Note"), 3, 0)
        grid.addWidget(self.kn_note, 3, 1, 1, 3)
        grid.addWidget(save, 4, 3)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(3, 1)
        layout.addWidget(card)

        self.kn_table = make_table(
            ["ID", "Problem", "Note", "Latitude", "Longitude", "Radius (m)", "Reported", "Active"]
        )
        header = self.kn_table.horizontalHeader()
        for column in range(self.kn_table.columnCount()):
            header.setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.kn_table, 1)

        bottom = QHBoxLayout()
        hint = QLabel("Reports apply to the next analysis. Resolved reports are kept, not deleted.")
        hint.setObjectName("hint")
        toggle = QPushButton("Mark resolved / active again")
        toggle.setObjectName("ghost")
        toggle.clicked.connect(self.on_toggle_knowledge)
        bottom.addWidget(hint)
        bottom.addStretch(1)
        bottom.addWidget(toggle)
        layout.addLayout(bottom)
        return page

    def on_save_knowledge(self):
        place = self.kn_place.value()
        if not isinstance(place, dict):
            self.on_status("Press Find and pick a place first, or report from the Analyse tab.")
            return
        kind = self.kn_kind.currentData()
        note = self.kn_note.text().strip() or config.KNOWLEDGE_KINDS[kind]["label"]
        try:
            database.insert_local_knowledge(
                note,
                kind,
                float(place["lat"]),
                float(place["lon"]),
                self.kn_radius.value(),
            )
        except (database.DatabaseError, OSError) as exc:
            log.exception("Could not save local knowledge")
            self.show_error("Could not save", f"The report could not be saved: {exc}")
            return
        self.kn_note.clear()
        self.refresh_knowledge()
        self.on_status("Report saved. Run the analysis again to see its effect.")

    @staticmethod
    def _table_text(table, row, col):
        item = table.item(row, col)
        return item.text() if item is not None else ""

    def on_toggle_knowledge(self):
        rows = self.kn_table.selectionModel().selectedRows()
        if not rows:
            self.on_status("Select a report first.")
            return
        row = rows[0].row()
        report_id = int(self._table_text(self.kn_table, row, 0))
        currently_active = self._table_text(self.kn_table, row, 7) == "Yes"
        try:
            database.set_local_knowledge_active(report_id, is_active=not currently_active)
        except (database.DatabaseError, OSError) as exc:
            log.exception("Could not toggle local knowledge")
            self.show_error("Toggle failed", f"Could not update the report: {exc}")
            return
        self.refresh_knowledge()

    def refresh_knowledge(self):
        try:
            reports = database.get_all_local_knowledge()
        except (database.DatabaseError, OSError) as exc:
            log.exception("Could not load local knowledge")
            self.show_error("Load failed", f"Could not read local knowledge reports: {exc}")
            return
        self.kn_table.setRowCount(len(reports))
        for row, report in enumerate(reports):
            kind_key = str(report["kind"])
            effect = config.KNOWLEDGE_KINDS.get(kind_key)
            label = effect["label"] if effect else kind_key
            has_place = report["lat"] is not None
            cells = [
                (str(report["id"]), True),
                (label, False),
                (str(report["note"]), False),
                (f"{report['lat']:.4f}" if has_place else "-", True),
                (f"{report['lon']:.4f}" if has_place else "-", True),
                (f"{report['radius_m']:.0f}" if has_place else "-", True),
                (str(report["reported_at"])[:16].replace("T", " "), False),
                ("Yes" if report["is_active"] else "No", False),
            ]
            for column, (text, numeric) in enumerate(cells):
                self.kn_table.setItem(row, column, make_item(text, numeric=numeric))

    def _build_history_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setSpacing(14)

        self.history_table = make_table(
            ["When", "Route", "Chunks", "Distance (km)", "Energy (kJ)", "Time (min)", "Mass (kg)"]
        )
        self.history_table.selectionModel().selectionChanged.connect(self.on_history_selection_changed)
        layout.addWidget(self.history_table, 1)

        bottom = QHBoxLayout()
        hint = QLabel("Every analysis is logged chunk by chunk. This is the dataset for future prediction work.")
        hint.setObjectName("hint")
        reload_btn = QPushButton("Reload selected run")
        reload_btn.setObjectName("ghost")
        reload_btn.clicked.connect(self.on_reload_history)
        refresh = QPushButton("Refresh")
        refresh.setObjectName("ghost")
        refresh.clicked.connect(self.refresh_history)
        export = QPushButton("Export all logs to CSV")
        export.clicked.connect(self.on_export_logs)
        bottom.addWidget(hint)
        bottom.addStretch(1)
        bottom.addWidget(reload_btn)
        bottom.addWidget(refresh)
        bottom.addWidget(export)
        layout.addLayout(bottom)

        self.reloaded_label = QLabel("Select a run above and press Reload to see its chunks.")
        self.reloaded_label.setObjectName("hint")
        self.reloaded_label.setVisible(False)
        layout.addWidget(self.reloaded_label)

        self.reloaded_table = make_table(
            ["#", "Length (m)", "Gradient (%)", "Surface", "Wind (m/s)", "Speed (km/h)", "Power (W)", "Time (s)"]
        )
        self.reloaded_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.reloaded_table.setVisible(False)
        self.reloaded_table.setMinimumHeight(180)
        layout.addWidget(self.reloaded_table, 1)

        return page

    def refresh_history(self):
        try:
            runs = database.get_run_history()
        except (database.DatabaseError, OSError) as exc:
            log.exception("Could not load run history")
            self.show_error("Load failed", f"Could not read analysis history: {exc}")
            return
        self.history_table.setRowCount(len(runs))
        for row, run in enumerate(runs):
            logged_at = str(run["logged_at"])
            route_name = str(run.get("route_name") or f"Route {run['route_id']}")
            cells = [
                (logged_at[:19].replace("T", " "), False),
                (route_name, False),
                (str(run["chunks"]), True),
                (f"{float(run['distance_m']) / 1000:.1f}", True),
                (f"{float(run['energy_j']) / 1000:.0f}", True),
                (f"{float(run['time_s']) / 60:.0f}", True),
                (f"{float(run['rider_mass']):.0f}", True),
            ]
            for column, (text, numeric) in enumerate(cells):
                item = make_item(text, numeric=numeric)
                if column == 0:
                    item.setData(Qt.ItemDataRole.UserRole, (run["route_id"], run["logged_at"]))
                self.history_table.setItem(row, column, item)

    def on_export_logs(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export logs", "cycloroute_logs.csv", "CSV files (*.csv)")
        if not path:
            return
        try:
            count = database.export_logs_csv(path)
        except (database.DatabaseError, OSError) as exc:
            log.exception("CSV export failed")
            self.show_error("Export failed", str(exc))
            return
        self.on_status(f"Exported {count} rows to {path}")

    def on_history_selection_changed(self):
        self.reloaded_label.setVisible(False)
        self.reloaded_table.setVisible(False)

    def on_reload_history(self):
        rows = self.history_table.selectionModel().selectedRows()
        if not rows:
            self.on_status("Select a run in the history table first.")
            return
        row = rows[0].row()
        first_cell = self.history_table.item(row, 0)
        if first_cell is None:
            return
        route_id, logged_at = first_cell.data(Qt.ItemDataRole.UserRole)
        try:
            chunks = database.get_segment_logs_for_run(route_id, logged_at)
        except (database.DatabaseError, OSError) as exc:
            log.exception("Could not reload run")
            self.show_error("Reload failed", f"Could not read the past run: {exc}")
            return
        self.show_reloaded_chunks(chunks)
        self.on_status(f"Reloaded {len(chunks)} chunks from {logged_at[:16].replace('T', ' ')}")

    def show_reloaded_chunks(self, chunks):
        self.reloaded_label.setText(f"Showing {len(chunks)} chunks from a past analysis.")
        self.reloaded_label.setVisible(True)
        self.reloaded_table.setVisible(True)
        self.reloaded_table.setRowCount(len(chunks))
        for row, chunk in enumerate(chunks):
            cells = [
                (str(int(chunk["chunk_index"]) + 1), True),
                (f"{float(chunk['length']):.0f}", True),
                (f"{float(chunk['gradient']):+.1f}", True),
                (pretty(str(chunk["surface"])), False),
                (f"{float(chunk['wind_speed']):.1f}", True),
                (f"{float(chunk['v_bike']) * 3.6:.1f}", True),
                (f"{float(chunk['power']):.0f}", True),
                (f"{float(chunk['time_s']):.0f}", True),
            ]
            for column, (text, numeric) in enumerate(cells):
                self.reloaded_table.setItem(row, column, make_item(text, numeric=numeric))

    def on_tab_changed(self, index):
        if index == 1:
            self.refresh_knowledge()
        elif index == 2:
            self.refresh_history()
