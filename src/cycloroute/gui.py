from PySide6.QtCore import QPoint, QPointF, Qt, QThread, Signal
from PySide6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QMenu,
    QPushButton,
    QGraphicsDropShadowEffect,
    QScrollArea,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from cycloroute import analysis, api
from cycloroute.database import Database
from cycloroute.ranking import rank_routes


STYLESHEET = """
QWidget { color: #182b3c; font-family: 'Inter', 'SF Pro Display', 'Segoe UI', sans-serif; font-size: 13px; }
QMainWindow { background: transparent; }
QLabel#eyebrow { color: #57778a; font-size: 11px; font-weight: 700; letter-spacing: 2px; }
QLabel#heroTitle { color: #10283a; font-size: 32px; font-weight: 700; }
QLabel#sectionTitle { color: #17364b; font-size: 18px; font-weight: 650; }
QLabel#muted { color: #657f91; }
QLabel#metric { color: #103751; font-size: 25px; font-weight: 700; }
QLabel#status { color: #557387; font-size: 12px; }
QFrame#glassCard { background-color: rgba(255, 255, 255, 183); border: 1px solid rgba(255,255,255,235); border-radius: 22px; }
QFrame#softCard { background-color: rgba(244, 250, 253, 185); border: 1px solid rgba(213,230,238,200); border-radius: 17px; }
QLineEdit, QDoubleSpinBox, QComboBox { background: rgba(255,255,255,205); border: 1px solid rgba(163,190,204,190); border-radius: 11px; padding: 10px 12px; min-height: 20px; selection-background-color: #3c88a5; }
QLineEdit:focus, QDoubleSpinBox:focus, QComboBox:focus { border: 1px solid #53a1ba; background: rgba(255,255,255,245); }
QMenu { background: rgba(255,255,255,245); border: 1px solid rgba(163,190,204,220); border-radius: 12px; padding: 5px; }
QMenu::item { color: #24485b; padding: 8px 16px; border-radius: 7px; }
QMenu::item:selected { background: rgba(83,161,186,45); color: #173c53; }
QPushButton { background: rgba(255,255,255,180); color: #24485b; border: 1px solid rgba(174,199,210,210); border-radius: 12px; padding: 10px 16px; font-weight: 650; }
QPushButton:hover { background: rgba(255,255,255,245); border-color: #7eacbf; }
QPushButton:disabled { color: #93a6b0; background: rgba(230,239,243,150); }
QPushButton#primaryButton { color: white; border: 1px solid rgba(255,255,255,90); background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #236b89, stop:1 #348da0); padding: 12px 20px; }
QPushButton#primaryButton:hover { background: #2b829c; }
QTabWidget::pane { border: 0; background: transparent; top: -1px; }
QTabBar { background: rgba(230,242,247,155); border: 1px solid rgba(255,255,255,200); border-radius: 14px; padding: 4px; }
QTabBar::tab { background: transparent; border: 0; border-radius: 10px; padding: 9px 18px; margin: 1px; color: #557286; font-weight: 600; }
QTabBar::tab:selected { background: rgba(255,255,255,225); color: #173c53; }
QTableWidget { background: rgba(255,255,255,145); alternate-background-color: rgba(238,247,250,145); border: 1px solid rgba(194,216,225,190); border-radius: 13px; gridline-color: rgba(200,218,226,140); selection-background-color: rgba(78,150,177,70); selection-color: #123b51; }
QHeaderView::section { color: #5b7788; background: rgba(232,243,247,210); border: 0; border-bottom: 1px solid rgba(190,213,222,180); padding: 8px; font-size: 11px; font-weight: 700; }
QTableCornerButton::section { background: rgba(232,243,247,210); border: 0; }
QScrollBar:vertical { width: 9px; background: transparent; margin: 2px; }
QScrollBar::handle:vertical { background: rgba(83,126,148,90); border-radius: 4px; min-height: 24px; }
"""


class GlassCard(QFrame):
    def __init__(self, soft=False, parent=None):
        super().__init__(parent)
        self.setObjectName("softCard" if soft else "glassCard")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(28 if not soft else 20)
        shadow.setOffset(0, 9 if not soft else 5)
        shadow.setColor(QColor(30, 66, 88, 34))
        self.setGraphicsEffect(shadow)


class Backdrop(QWidget):
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        gradient = QLinearGradient(0, 0, self.width(), self.height())
        gradient.setColorAt(0, QColor("#dbeef4"))
        gradient.setColorAt(0.48, QColor("#e9f2f4"))
        gradient.setColorAt(1, QColor("#dce9f1"))
        painter.fillRect(self.rect(), QBrush(gradient))
        for x, y, radius, color in (
            (0.08, 0.06, 240, QColor(121, 194, 203, 54)),
            (0.92, 0.17, 290, QColor(133, 171, 213, 48)),
            (0.73, 1.0, 370, QColor(110, 178, 191, 34)),
        ):
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(QPointF(self.width() * x, self.height() * y), radius, radius)


class ElevationProfile(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(155)
        self.setMaximumHeight(210)
        self._elevations = []

    def set_route(self, result):
        self._elevations = []
        if result is not None:
            for item in result.chunks:
                elevation = item.chunk.start.elevation_m or 0
                self._elevations.append(float(elevation))
            if result.chunks:
                last_elevation = result.chunks[-1].chunk.end.elevation_m or 0
                self._elevations.append(float(last_elevation))
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(175, 201, 211, 170), 1))
        painter.drawLine(18, self.height() - 24, self.width() - 12, self.height() - 24)
        if len(self._elevations) < 2:
            painter.setPen(QColor("#7891a0"))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Elevation profile will appear here")
            return
        low, high = min(self._elevations), max(self._elevations)
        span = max(high - low, 1.0)
        left, right, top, bottom = 18.0, self.width() - 12.0, 14.0, self.height() - 25.0
        points = []
        for index in range(len(self._elevations)):
            value = self._elevations[index]
            x_position = left + index * (right - left) / (len(self._elevations) - 1)
            y_position = bottom - (value - low) / span * (bottom - top)
            points.append(QPointF(x_position, y_position))
        path = QPainterPath(points[0])
        for point in points[1:]:
            path.lineTo(point)
        area = QPainterPath(path)
        area.lineTo(right, bottom)
        area.lineTo(left, bottom)
        area.closeSubpath()
        fill = QLinearGradient(0, top, 0, bottom)
        fill.setColorAt(0, QColor(67, 151, 174, 100))
        fill.setColorAt(1, QColor(67, 151, 174, 8))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawPath(area)
        painter.setPen(QPen(QColor("#3487a0"), 2.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)
        painter.setPen(QColor("#6e8998"))
        painter.drawText(18, self.height() - 5, f"{low:.0f} m")
        painter.drawText(self.width() - 60, self.height() - 5, f"{high:.0f} m")


class AnalysisWorker(QThread):
    completed = Signal(object)
    failed = Signal(str)

    def __init__(self, operation, *args):
        super().__init__()
        self.operation = operation
        self.args = args

    def run(self):
        try:
            self.completed.emit(self.operation(*self.args))
        except Exception as exc:
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    def __init__(self, database=None, analyzer=None, place_searcher=None):
        super().__init__()
        self.database = database or Database()
        self.analyzer = analyzer or self._perform_analysis
        self.place_searcher = place_searcher or api.search_places
        self.results = []
        self._worker = None
        self._place_workers = {}
        self._place_menus = {}
        self.chosen_places = {}
        self.setWindowTitle("CycloRoute — Ride, understood.")
        self.setMinimumSize(980, 740)
        self.resize(1240, 920)
        self.setStyleSheet(STYLESHEET)

        backdrop = Backdrop()
        self.setCentralWidget(backdrop)
        root = QVBoxLayout(backdrop)
        root.setContentsMargins(26, 22, 26, 24)
        root.setSpacing(18)
        root.addLayout(self._header())
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.addTab(self._build_analyse_tab(), "Analyse")
        self.tabs.addTab(self._build_knowledge_tab(), "Local knowledge")
        self.tabs.addTab(self._build_history_tab(), "History")
        root.addWidget(self.tabs, 1)

    def _header(self):
        layout = QHBoxLayout()
        identity = QVBoxLayout()
        eyebrow = QLabel("C Y C L O R O U T E")
        eyebrow.setObjectName("eyebrow")
        title = QLabel("Ride, understood.")
        title.setObjectName("heroTitle")
        identity.addWidget(eyebrow)
        identity.addWidget(title)
        layout.addLayout(identity)
        layout.addStretch(1)
        self.connection_badge = QLabel("●  Ready when you are")
        self.connection_badge.setObjectName("muted")
        layout.addWidget(self.connection_badge, alignment=Qt.AlignmentFlag.AlignVCenter)
        return layout

    def _card_layout(self, card, margins=(20, 18, 20, 18)):
        layout = QVBoxLayout(card)
        layout.setContentsMargins(margins[0], margins[1], margins[2], margins[3])
        layout.setSpacing(12)
        return layout

    def _build_analyse_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 12, 8, 8)
        layout.setSpacing(14)

        intro = QHBoxLayout()
        intro_labels = QVBoxLayout()
        title = QLabel("Find your next great ride")
        title.setObjectName("sectionTitle")
        description = QLabel("Compare the effort behind each route, not just the distance.")
        description.setObjectName("muted")
        intro_labels.addWidget(title)
        intro_labels.addWidget(description)
        intro.addLayout(intro_labels)
        intro.addStretch(1)
        layout.addLayout(intro)

        form_card = GlassCard()
        form_layout = self._card_layout(form_card)
        fields = QHBoxLayout()
        self.origin_input = QLineEdit()
        self.origin_input.setPlaceholderText("Starting place")
        self.origin_input.setAccessibleName("Starting place")
        self.origin_input.returnPressed.connect(self._search_current_place)
        self.origin_input.textEdited.connect(self._place_text_edited)
        self.destination_input = QLineEdit()
        self.destination_input.setPlaceholderText("Destination")
        self.destination_input.setAccessibleName("Destination")
        self.destination_input.returnPressed.connect(self._search_current_place)
        self.destination_input.textEdited.connect(self._place_text_edited)
        fields.addWidget(self._labeled_field("FROM", self.origin_input), 1)
        fields.addWidget(self._labeled_field("TO", self.destination_input), 1)
        form_layout.addLayout(fields)
        controls = QHBoxLayout()
        self.mass_input = QDoubleSpinBox()
        self.mass_input.setRange(1, 300)
        self.mass_input.setValue(80)
        self.mass_input.setSuffix(" kg")
        self.speed_input = QDoubleSpinBox()
        self.speed_input.setRange(1, 80)
        self.speed_input.setValue(20)
        self.speed_input.setSuffix(" km/h")
        controls.addWidget(self._labeled_field("RIDER + BIKE", self.mass_input))
        controls.addWidget(self._labeled_field("CRUISING SPEED", self.speed_input))
        controls.addStretch(1)
        self.analyse_button = QPushButton("Analyse routes  →")
        self.analyse_button.setObjectName("primaryButton")
        self.analyse_button.clicked.connect(self._start_analysis)
        controls.addWidget(self.analyse_button, alignment=Qt.AlignmentFlag.AlignBottom)
        form_layout.addLayout(controls)
        layout.addWidget(form_card)

        self.status_label = QLabel("Enter two places to compare up to three cycling routes.")
        self.status_label.setObjectName("status")
        layout.addWidget(self.status_label)

        result_row = QHBoxLayout()
        routes_card = GlassCard()
        routes_layout = self._card_layout(routes_card)
        routes_heading = QLabel("ROUTE COMPARISON")
        routes_heading.setObjectName("eyebrow")
        routes_layout.addWidget(routes_heading)
        self.routes_table = QTableWidget(0, 6)
        self.routes_table.setHorizontalHeaderLabels(["ROUTE", "SCORE", "TIME", "DISTANCE", "CLIMB", "ENERGY"])
        self._configure_table(self.routes_table)
        self.routes_table.setMinimumHeight(190)
        self.routes_table.itemSelectionChanged.connect(self._select_route)
        routes_layout.addWidget(self.routes_table)
        result_row.addWidget(routes_card, 3)

        profile_card = GlassCard()
        profile_layout = self._card_layout(profile_card)
        profile_title = QLabel("ELEVATION PROFILE")
        profile_title.setObjectName("eyebrow")
        profile_layout.addWidget(profile_title)
        self.profile = ElevationProfile()
        profile_layout.addWidget(self.profile)
        self.route_summary = QLabel("Select a route to see its profile.")
        self.route_summary.setObjectName("muted")
        self.route_summary.setWordWrap(True)
        profile_layout.addWidget(self.route_summary)
        result_row.addWidget(profile_card, 2)
        layout.addLayout(result_row, 2)

        chunks_card = GlassCard(soft=True)
        chunks_layout = self._card_layout(chunks_card, (16, 13, 16, 13))
        chunk_title = QLabel("EFFORT, CHUNK BY CHUNK")
        chunk_title.setObjectName("eyebrow")
        chunks_layout.addWidget(chunk_title)
        self.chunks_table = QTableWidget(0, 6)
        self.chunks_table.setHorizontalHeaderLabels(["SEGMENT", "DISTANCE", "GRADE", "SURFACE", "TIME", "ENERGY"])
        self._configure_table(self.chunks_table)
        self.chunks_table.setMaximumHeight(190)
        chunks_layout.addWidget(self.chunks_table)
        layout.addWidget(chunks_card, 1)
        return self._scroll_page(page)

    def _labeled_field(self, label_text, field):
        wrapper = QWidget()
        layout = QVBoxLayout(wrapper)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)
        label = QLabel(label_text)
        label.setObjectName("eyebrow")
        layout.addWidget(label)
        layout.addWidget(field)
        return wrapper

    @staticmethod
    def _scroll_page(page):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background: transparent; border: 0;")
        scroll.setWidget(page)
        return scroll

    @staticmethod
    def _configure_table(table):
        table.setAlternatingRowColors(True)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        table.verticalHeader().setVisible(False)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

    @staticmethod
    def _fill_row(table, row, values, first_column_data=None):
        for column in range(len(values)):
            cell = QTableWidgetItem(str(values[column]))
            if column == 0 and first_column_data is not None:
                cell.setData(Qt.ItemDataRole.UserRole, first_column_data)
            table.setItem(row, column, cell)

    def _build_knowledge_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 12, 8, 8)
        layout.setSpacing(14)
        title = QLabel("The details locals know")
        title.setObjectName("sectionTitle")
        subtitle = QLabel("Add a road condition and CycloRoute will account for it near that point.")
        subtitle.setObjectName("muted")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        card = GlassCard()
        form = self._card_layout(card)
        row = QHBoxLayout()
        self.report_latitude = QDoubleSpinBox()
        self.report_latitude.setRange(-90, 90)
        self.report_latitude.setDecimals(6)
        self.report_latitude.setPrefix("Lat ")
        self.report_longitude = QDoubleSpinBox()
        self.report_longitude.setRange(-180, 180)
        self.report_longitude.setDecimals(6)
        self.report_longitude.setPrefix("Lon ")
        self.report_radius = QDoubleSpinBox()
        self.report_radius.setRange(10, 10_000)
        self.report_radius.setValue(300)
        self.report_radius.setSuffix(" m")
        self.report_type = QComboBox()
        self.report_type.addItems(["waterlogging", "potholes", "loose gravel", "roadworks"])
        self.report_notes = QLineEdit()
        self.report_notes.setPlaceholderText("Optional note")
        self.add_report_button = QPushButton("Add report")
        self.add_report_button.setObjectName("primaryButton")
        self.add_report_button.clicked.connect(self._add_report)
        for widget in (self.report_latitude, self.report_longitude, self.report_radius, self.report_type, self.report_notes):
            row.addWidget(widget, 1)
        row.addWidget(self.add_report_button)
        form.addLayout(row)
        layout.addWidget(card)

        list_card = GlassCard()
        list_layout = self._card_layout(list_card)
        list_heading = QLabel("YOUR LOCAL REPORTS")
        list_heading.setObjectName("eyebrow")
        list_layout.addWidget(list_heading)
        self.reports_table = QTableWidget(0, 5)
        self.reports_table.setHorizontalHeaderLabels(["TYPE", "LOCATION", "RADIUS", "NOTE", "REPORTED"])
        self._configure_table(self.reports_table)
        list_layout.addWidget(self.reports_table, 1)
        actions = QHBoxLayout()
        actions.addStretch(1)
        self.delete_report_button = QPushButton("Remove selected")
        self.delete_report_button.clicked.connect(self._delete_report)
        actions.addWidget(self.delete_report_button)
        list_layout.addLayout(actions)
        layout.addWidget(list_card, 1)
        self._refresh_reports()
        return self._scroll_page(page)

    def _build_history_tab(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(8, 12, 8, 8)
        layout.setSpacing(14)
        heading = QHBoxLayout()
        labels = QVBoxLayout()
        title = QLabel("Your rides, remembered")
        title.setObjectName("sectionTitle")
        subtitle = QLabel("Recent comparisons are stored privately on this device.")
        subtitle.setObjectName("muted")
        labels.addWidget(title)
        labels.addWidget(subtitle)
        heading.addLayout(labels)
        heading.addStretch(1)
        self.export_button = QPushButton("Export segments as CSV")
        self.export_button.clicked.connect(self._export_csv)
        heading.addWidget(self.export_button, alignment=Qt.AlignmentFlag.AlignVCenter)
        layout.addLayout(heading)

        card = GlassCard()
        history_layout = self._card_layout(card)
        self.history_table = QTableWidget(0, 6)
        self.history_table.setHorizontalHeaderLabels(["DATE", "FROM", "TO", "ROUTE", "TIME", "ENERGY"])
        self._configure_table(self.history_table)
        self.history_table.itemSelectionChanged.connect(self._load_history_selection)
        history_layout.addWidget(self.history_table, 2)
        details_label = QLabel("SAVED SEGMENTS")
        details_label.setObjectName("eyebrow")
        history_layout.addWidget(details_label)
        self.history_chunks = QTableWidget(0, 5)
        self.history_chunks.setHorizontalHeaderLabels(["SEGMENT", "DISTANCE", "GRADE", "SURFACE", "ENERGY"])
        self._configure_table(self.history_chunks)
        self.history_chunks.setMaximumHeight(220)
        history_layout.addWidget(self.history_chunks)
        layout.addWidget(card, 1)
        self._refresh_history()
        return self._scroll_page(page)

    def _place_input(self, place_key):
        if place_key == "origin":
            return self.origin_input
        return self.destination_input

    def _place_key(self, field):
        if field is self.origin_input:
            return "origin"
        return "destination"

    def _search_current_place(self):
        field = self.sender()
        self._search_places(self._place_key(field))

    def _place_text_edited(self, text):
        field = self.sender()
        self._clear_place_choice(self._place_key(field))

    def _clear_place_choice(self, place_key):
        self.chosen_places.pop(place_key, None)

    def _search_places(self, place_key):
        field = self._place_input(place_key)
        query = field.text().strip()
        if not query:
            self.status_label.setText("Type a place name before searching.")
            return

        self.chosen_places.pop(place_key, None)
        field.setEnabled(False)
        self.status_label.setText(f"Searching for {query}…")
        worker = AnalysisWorker(self.place_searcher, query)
        worker.place_key = place_key
        worker.place_query = query
        self._place_workers[place_key] = worker
        worker.completed.connect(self._place_search_completed)
        worker.failed.connect(self._place_search_failed)
        worker.finished.connect(self._place_search_finished)
        worker.start()

    def _place_search_completed(self, places):
        worker = self.sender()
        self._show_place_results(worker.place_key, worker.place_query, places)

    def _place_search_failed(self, message):
        worker = self.sender()
        place_key = worker.place_key
        query = worker.place_query
        field = self._place_input(place_key)
        if field.text().strip() == query:
            self.status_label.setText(f"Couldn’t search for places: {message}")

    def _place_search_finished(self):
        worker = self.sender()
        field = self._place_input(worker.place_key)
        field.setEnabled(True)

    def _show_place_results(self, place_key, query, places):
        field = self._place_input(place_key)
        if field.text().strip() != query:
            return
        if not places:
            self.status_label.setText("No places found. Try another spelling or a nearby landmark.")
            return

        old_menu = self._place_menus.get(place_key)
        if old_menu is not None:
            old_menu.hide()
            old_menu.deleteLater()
        menu = QMenu(self)
        menu.setProperty("place_key", place_key)
        for label, coordinate in places:
            action = menu.addAction(label)
            action.setData((label, coordinate))
        menu.triggered.connect(self._place_suggestion_selected)
        self._place_menus[place_key] = menu
        self.status_label.setText("Choose the correct place from the suggestions.")
        menu.popup(field.mapToGlobal(QPoint(0, field.height())))

    def _place_suggestion_selected(self, action):
        menu = self.sender()
        place_key = menu.property("place_key")
        label, coordinate = action.data()
        self._choose_place(place_key, label, coordinate)

    def _choose_place(self, place_key, label, coordinate):
        field = self._place_input(place_key)
        field.setText(label)
        self.chosen_places[place_key] = (label, coordinate)
        menu = self._place_menus.get(place_key)
        if menu is not None:
            menu.hide()

    def _perform_analysis(self, origin, destination, mass_kg, speed_kmh):
        route_options = api.get_routes(origin, destination)
        reports = self.database.list_reports()
        results = analysis.analyse_alternatives(route_options, mass_kg, speed_kmh, reports)
        return rank_routes(results)

    def _start_analysis(self):
        origin = self.origin_input.text().strip()
        destination = self.destination_input.text().strip()
        if not origin or not destination:
            self.status_label.setText("Add both a starting place and destination to continue.")
            return
        if "origin" not in self.chosen_places or "destination" not in self.chosen_places:
            self.status_label.setText("Choose a place from the suggestions for both fields before continuing.")
            return
        self.analyse_button.setEnabled(False)
        self.analyse_button.setText("Analysing…")
        self.status_label.setText("Searching routes and modelling terrain, surface, and wind…")
        mass = self.mass_input.value()
        speed = self.speed_input.value()
        origin_coordinate = self.chosen_places["origin"][1]
        destination_coordinate = self.chosen_places["destination"][1]
        self._worker = AnalysisWorker(
            self.analyzer, origin_coordinate, destination_coordinate, mass, speed
        )
        self._worker.completed.connect(self._analysis_complete)
        self._worker.failed.connect(self._analysis_failed)
        self._worker.start()

    def _analysis_complete(self, results):
        self.analyse_button.setEnabled(True)
        self.analyse_button.setText("Analyse routes  →")
        self.results = results
        self.routes_table.setRowCount(0)
        for index, result in enumerate(results):
            row = self.routes_table.rowCount()
            self.routes_table.insertRow(row)
            values = [
                result.name,
                f"{result.ranking_score:.2f}",
                f"{result.total_time_s / 60:.0f} min",
                f"{result.total_distance_m / 1000:.1f} km",
                f"{result.total_climb_m:.0f} m",
                f"{result.total_energy_j / 1000:.0f} kJ",
            ]
            self._fill_row(self.routes_table, row, values, index)
            origin = self.origin_input.text().strip()
            destination = self.destination_input.text().strip()
            self.database.save_run(result, origin, destination)
        warning_set = set()
        for result in results:
            for warning in result.warnings:
                warning_set.add(warning)
        warnings = sorted(warning_set)
        if warnings:
            self.status_label.setText("  •  ".join(warnings))
        else:
            route_word = "route" if len(results) == 1 else "routes"
            self.status_label.setText(
                f"Compared {len(results)} {route_word}. Lower scores balance time and energy."
            )
        self.connection_badge.setText("●  Analysis complete")
        if results:
            self.routes_table.selectRow(0)
        self._refresh_history()

    def _analysis_failed(self, message):
        self.analyse_button.setEnabled(True)
        self.analyse_button.setText("Analyse routes  →")
        self.status_label.setText(f"Couldn’t complete analysis: {message}")
        self.connection_badge.setText("●  Needs attention")

    def _select_route(self):
        selected = self.routes_table.selectedItems()
        if not selected:
            return
        index = selected[0].data(Qt.ItemDataRole.UserRole)
        if index is None:
            index = self.routes_table.currentRow()
        if not 0 <= int(index) < len(self.results):
            return
        result = self.results[int(index)]
        self.profile.set_route(result)
        self.route_summary.setText(f"{result.explanation}\n{result.total_climb_m:.0f} m climbing · {result.total_energy_j / 1000:.0f} kJ estimated effort")
        self.chunks_table.setRowCount(0)
        for item in result.chunks:
            row = self.chunks_table.rowCount()
            self.chunks_table.insertRow(row)
            grade = 0
            if item.chunk.distance_m:
                grade = item.chunk.elevation_gain_m / item.chunk.distance_m * 100
            values = [
                str(item.chunk.index),
                f"{item.chunk.distance_m:.0f} m",
                f"{grade:+.1f}%",
                item.chunk.surface.replace("_", " ").title(),
                f"{item.time_s / 60:.1f} min",
                f"{item.energy_j / 1000:.1f} kJ",
            ]
            self._fill_row(self.chunks_table, row, values)

    def _add_report(self):
        try:
            latitude = self.report_latitude.value()
            longitude = self.report_longitude.value()
            radius = self.report_radius.value()
            report_type = self.report_type.currentText()
            notes = self.report_notes.text()
            self.database.add_report(latitude, longitude, radius, report_type, notes)
            self.report_notes.clear()
            self._refresh_reports()
        except (ValueError, OSError) as exc:
            QMessageBox.warning(self, "Report not saved", str(exc))

    def _refresh_reports(self):
        if not hasattr(self, "reports_table"):
            return
        reports = self.database.list_reports()
        self.reports_table.setRowCount(len(reports))
        for row in range(len(reports)):
            report = reports[row]
            values = [
                report.report_type.title(),
                f"{report.latitude:.5f}, {report.longitude:.5f}",
                f"{report.radius_m:.0f} m",
                report.notes,
                report.created_at[:10],
            ]
            self._fill_row(self.reports_table, row, values, report.report_id)

    def _delete_report(self):
        row = self.reports_table.currentRow()
        if row < 0:
            return
        first_cell = self.reports_table.item(row, 0)
        if first_cell is None:
            return
        report_id = first_cell.data(Qt.ItemDataRole.UserRole)
        if report_id is not None:
            self.database.delete_report(int(report_id))
            self._refresh_reports()

    def _refresh_history(self):
        if not hasattr(self, "history_table"):
            return
        runs = self.database.list_runs(50)
        self.history_table.setRowCount(len(runs))
        for row in range(len(runs)):
            run = runs[row]
            date_text = run["created_at"][:16].replace("T", " ")
            values = [
                date_text,
                run["origin"],
                run["destination"],
                run["route_name"],
                f"{run['time_s'] / 60:.0f} min",
                f"{run['energy_j'] / 1000:.0f} kJ",
            ]
            self._fill_row(self.history_table, row, values, run["id"])

    def _load_history_selection(self):
        row = self.history_table.currentRow()
        if row < 0 or self.history_table.item(row, 0) is None:
            return
        run_id = self.history_table.item(row, 0).data(Qt.ItemDataRole.UserRole)
        if run_id is None:
            return
        chunks = self.database.load_chunks(int(run_id))
        self.history_chunks.setRowCount(len(chunks))
        for row_index in range(len(chunks)):
            chunk = chunks[row_index]
            grade = 0
            if chunk["distance_m"]:
                grade = chunk["elevation_gain_m"] / chunk["distance_m"] * 100
            values = [
                str(chunk["chunk_index"]),
                f"{chunk['distance_m']:.0f} m",
                f"{grade:+.1f}%",
                chunk["surface"].replace("_", " ").title(),
                f"{chunk['energy_j'] / 1000:.1f} kJ",
            ]
            self._fill_row(self.history_chunks, row_index, values)

    def _export_csv(self):
        dialog_result = QFileDialog.getSaveFileName(
            self, "Export segment history", "cycloroute-segments.csv", "CSV files (*.csv)"
        )
        destination = dialog_result[0]
        if not destination:
            return
        try:
            self.database.export_csv(destination)
        except OSError as exc:
            QMessageBox.warning(self, "Export failed", str(exc))
