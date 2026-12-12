import os

import pytest
from PySide6.QtWidgets import QApplication, QMessageBox

from cycloroute import database, gui
from cycloroute.api_handler import ApiError, NoInternetError, PlaceNotFoundError, RateLimitError

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")


@pytest.fixture(scope="session", name="app")
def _app():
    application = QApplication.instance() or QApplication([])
    if isinstance(application, QApplication):
        application.setStyleSheet(gui.STYLE)
    return application


@pytest.fixture(name="window")
def _window(app, temp_db, monkeypatch):
    errors = []
    titles = []

    def fake_show_error(_self, title, message):
        titles.append(title)
        errors.append(message)

    monkeypatch.setattr(gui.MainWindow, "show_error", fake_show_error)
    win = gui.MainWindow()
    setattr(win, "errors", errors)
    setattr(win, "error_titles", titles)
    return win


def settle(app, win):
    for thread in list(win._threads):
        thread.wait(5000)
    app.processEvents()


PLACE_A = {"display_name": "Alpha, Somewhere", "lat": 10.0, "lon": 78.0}
PLACE_B = {"display_name": "Beta, Somewhere", "lat": 10.1, "lon": 78.1}


def fake_result():
    chunk = {
        "length": 500.0,
        "gradient": 1.5,
        "surface": "waterlogged",
        "wind_speed": 3.0,
        "v_bike": 3.3,
        "power": 120.0,
        "time_s": 150.0,
        "notes": ["Waterlogged or flooded"],
        "lat": 10.05,
        "lon": 78.05,
    }
    return {
        "start": PLACE_A,
        "end": PLACE_B,
        "route_id": 1,
        "run_at": None,
        "chunks": [chunk, dict(chunk)],
        "totals": {"distance_m": 1000.0, "energy_j": 54000.0, "time_s": 300.0, "avg_power_w": 180.0, "climb_m": 12.0},
        "profile": [(0.0, 5.0), (500.0, 10.0), (1000.0, 17.0)],
        "warnings": ["Wind data unavailable - assumed calm."],
    }


def test_analyse_fills_tiles_table_and_warning(app, window, monkeypatch):
    monkeypatch.setattr(gui, "analyse_route", lambda *a, **k: fake_result())
    window.start_input.set_place(PLACE_A)
    window.end_input.set_place(PLACE_B)
    window.on_analyse()
    assert not window.analyse_button.isEnabled()
    settle(app, window)
    assert window.analyse_button.isEnabled()
    assert window.tile_distance.value.text() == "1.0 km"
    assert window.tile_energy.value.text() == "54 kJ"
    assert window.table.rowCount() == 2
    assert window.table.item(0, 8).text() == "Waterlogged or flooded"
    assert not window.warning_label.isHidden()
    assert window._bias == (10.0, 78.0)
    assert window.profile.grab().width() > 0


def test_comparison_table_ranks_routes_and_selection_updates_results(app, window, monkeypatch):
    first = fake_result()
    first.update(
        {
            "route_name": "Route A",
            "distance_m": 1000.0,
            "time_s": 300.0,
            "energy_j": 54000.0,
            "total_climb_m": 12.0,
        }
    )
    second = fake_result()
    second["route_name"] = "Route B"
    second["distance_m"] = 2000.0
    second["time_s"] = 600.0
    second["energy_j"] = 100000.0
    second["total_climb_m"] = 25.0
    second["totals"] = {
        "distance_m": 2000.0,
        "energy_j": 100000.0,
        "time_s": 600.0,
        "avg_power_w": 166.7,
        "climb_m": 25.0,
    }
    monkeypatch.setattr(gui, "analyse_alternatives", lambda *args, **kwargs: [first, second])
    window.start_input.set_place(PLACE_A)
    window.end_input.set_place(PLACE_B)

    window.on_analyse()
    settle(app, window)

    assert window.comparison_table.columnCount() == 7
    assert window.comparison_table.rowCount() == 2
    assert window.comparison_table.item(0, 0).text() == "1"
    assert window.comparison_table.item(0, 1).text() == "Route A"
    assert window.comparison_table.item(0, 6).text().startswith("Best balance")
    assert window.tile_energy.value.text() == "54 kJ"

    window.comparison_table.selectRow(1)
    assert window.tile_energy.value.text() == "100 kJ"
    assert window.tile_distance.value.text() == "2.0 km"
    assert window._last_result["route_name"] == "Route B"


def test_route_and_chunk_selection_update_map(window, monkeypatch):
    result = fake_result()
    map_updates = []
    monkeypatch.setattr(window.map_view, "set_route", lambda route, index=None: map_updates.append((route, index)))
    window._ranked_results = [result]
    window.comparison_table.setRowCount(1)

    window.comparison_table.selectRow(0)
    assert map_updates[-1] == (result, None)

    window.table.selectRow(1)
    assert map_updates[-1] == (result, 1)

    window.comparison_table.clearSelection()
    assert map_updates[-1] == (None, None)


def test_failed_analysis_shows_message_and_reenables_button(app, window, monkeypatch):
    def broken(*args, **kwargs):
        raise ApiError("No internet connection, or the server cannot be reached.")

    monkeypatch.setattr(gui, "analyse_route", broken)
    window.start_input.set_place(PLACE_A)
    window.end_input.set_place(PLACE_B)
    window.on_analyse()
    settle(app, window)
    assert window.errors == ["No internet connection, or the server cannot be reached."]
    assert window.analyse_button.isEnabled()


def test_unexpected_error_is_reported_not_crashing(app, window, monkeypatch):
    def bug(*args, **kwargs):
        raise KeyError("oops")

    monkeypatch.setattr(gui, "analyse_route", bug)
    window.start_input.set_place(PLACE_A)
    window.end_input.set_place(PLACE_B)
    window.on_analyse()
    settle(app, window)
    assert "Unexpected error" in window.errors[0]


@pytest.mark.usefixtures("app")
def test_empty_inputs_are_rejected(window):
    window.on_analyse()
    assert window.errors
    assert window.analyse_button.isEnabled()


def test_place_search_fills_dropdown(app, window, monkeypatch):
    monkeypatch.setattr(gui, "search_places", lambda text, bias=None: [PLACE_A, PLACE_B])
    window.start_input.combo.setEditText("alph")
    window.start_input.search()
    settle(app, window)
    assert window.start_input.combo.count() == 2
    assert window.start_input.value() == PLACE_A
    window.start_input.combo.setEditText("something typed later")
    assert window.start_input.value() == "something typed later"


def test_local_knowledge_flow(app, window, monkeypatch):
    monkeypatch.setattr(gui, "analyse_route", lambda *a, **k: fake_result())
    window.start_input.set_place(PLACE_A)
    window.end_input.set_place(PLACE_B)
    window.on_analyse()
    settle(app, window)

    window.table.selectRow(1)
    window.on_report_chunk()
    assert window.tabs.currentIndex() == 1
    window.kn_note.setText("flooded after rain")
    window.on_save_knowledge()
    assert window.kn_table.rowCount() == 1
    assert window.kn_table.item(0, 2).text() == "flooded after rain"
    assert window.kn_table.item(0, 7).text() == "Yes"

    window.kn_table.selectRow(0)
    window.on_toggle_knowledge()
    assert window.kn_table.item(0, 7).text() == "No"


def test_save_report_needs_a_chosen_place(window):
    window.kn_place.combo.setEditText("typed but never searched")
    window.on_save_knowledge()
    assert window.kn_table.rowCount() == 0


def test_history_tab_lists_runs(window):
    route_id = database.insert_route("A to B", "A", "B")
    database.insert_segment_logs(
        [
            {
                "route_id": route_id,
                "chunk_index": 0,
                "length": 500.0,
                "gradient": 1.0,
                "surface": "asphalt",
                "wind_speed": 1.0,
                "wind_direction": 0.0,
                "rider_mass": 85.0,
                "v_bike": 5.0,
                "force_gravity": 1.0,
                "force_rolling": 1.0,
                "force_aero": 1.0,
                "power": 50.0,
                "time_s": 100.0,
            }
        ]
    )
    window.refresh_history()
    assert window.history_table.rowCount() == 1
    assert window.history_table.item(0, 1).text() == "A to B"


def test_history_reload_shows_chunks(window):
    route_id = database.insert_route("X to Y", "X", "Y")
    logged_at = database.insert_segment_logs(
        [
            {
                "route_id": route_id,
                "chunk_index": 0,
                "length": 500.0,
                "gradient": 2.0,
                "surface": "asphalt",
                "wind_speed": 1.0,
                "wind_direction": 0.0,
                "rider_mass": 85.0,
                "v_bike": 5.0,
                "force_gravity": 1.0,
                "force_rolling": 1.0,
                "force_aero": 1.0,
                "power": 50.0,
                "time_s": 100.0,
            },
            {
                "route_id": route_id,
                "chunk_index": 1,
                "length": 480.0,
                "gradient": -1.0,
                "surface": "gravel",
                "wind_speed": 2.0,
                "wind_direction": 180.0,
                "rider_mass": 85.0,
                "v_bike": 4.5,
                "force_gravity": 1.0,
                "force_rolling": 1.0,
                "force_aero": 1.0,
                "power": 60.0,
                "time_s": 106.0,
            },
        ]
    )
    assert logged_at is not None
    chunks = database.get_segment_logs_for_run(route_id, logged_at)
    window.show_reloaded_chunks(chunks)
    assert window.reloaded_table.rowCount() == 2
    assert window.reloaded_table.item(0, 0).text() == "1"
    assert window.reloaded_table.item(1, 0).text() == "2"
    assert window.reloaded_table.item(0, 3).text() == "Asphalt"
    assert window.reloaded_table.item(1, 3).text() == "Gravel"


def test_helpers():
    assert gui.format_duration(143 * 60) == "2 h 23 min"
    assert gui.format_duration(30 * 60) == "30 min"
    assert gui.pretty("paving_stones") == "Paving stones"


def test_history_reload_with_two_routes(window, monkeypatch):
    monkeypatch.setattr(database, "now_text", lambda: "2025-01-01T00:00:00.000")

    route_id_1 = database.insert_route("A to B", "A", "B")
    database.insert_segment_logs(
        [
            {
                "route_id": route_id_1,
                "chunk_index": 0,
                "length": 500.0,
                "gradient": 1.0,
                "surface": "asphalt",
                "wind_speed": 1.0,
                "wind_direction": 0.0,
                "rider_mass": 85.0,
                "v_bike": 5.0,
                "force_gravity": 1.0,
                "force_rolling": 1.0,
                "force_aero": 1.0,
                "power": 50.0,
                "time_s": 100.0,
            }
        ]
    )

    route_id_2 = database.insert_route("C to D", "C", "D")
    database.insert_segment_logs(
        [
            {
                "route_id": route_id_2,
                "chunk_index": 0,
                "length": 400.0,
                "gradient": 2.0,
                "surface": "gravel",
                "wind_speed": 2.0,
                "wind_direction": 90.0,
                "rider_mass": 90.0,
                "v_bike": 4.0,
                "force_gravity": 2.0,
                "force_rolling": 2.0,
                "force_aero": 2.0,
                "power": 80.0,
                "time_s": 100.0,
            },
            {
                "route_id": route_id_2,
                "chunk_index": 1,
                "length": 600.0,
                "gradient": -1.0,
                "surface": "sand",
                "wind_speed": 0.0,
                "wind_direction": 0.0,
                "rider_mass": 90.0,
                "v_bike": 4.0,
                "force_gravity": -1.0,
                "force_rolling": 3.0,
                "force_aero": 1.0,
                "power": 90.0,
                "time_s": 150.0,
            },
        ]
    )

    window.refresh_history()
    assert window.history_table.rowCount() == 2

    row_ab = None
    row_cd = None
    for r in range(window.history_table.rowCount()):
        name = window.history_table.item(r, 1).text()
        if name == "A to B":
            row_ab = r
        elif name == "C to D":
            row_cd = r
    assert row_ab is not None
    assert row_cd is not None

    window.history_table.selectRow(row_ab)
    window.on_reload_history()
    assert window.reloaded_table.rowCount() == 1
    assert window.reloaded_table.item(0, 3).text() == "Asphalt"

    window.history_table.selectRow(row_cd)
    window.on_reload_history()
    assert window.reloaded_table.rowCount() == 2
    assert window.reloaded_table.item(0, 3).text() == "Gravel"
    assert window.reloaded_table.item(1, 3).text() == "Sand"


@pytest.mark.parametrize(
    ("error", "title"),
    [
        (RateLimitError("x"), "Rate limit reached"),
        (NoInternetError("x"), "No internet connection"),
        (PlaceNotFoundError("x"), "Place not found"),
        (ApiError("x"), "Online service problem"),
        (ValueError("x"), "Check your input"),
    ],
)
def test_describe_error_picks_the_title(error, title):
    assert gui.describe_error(error)[0] == title


def test_describe_error_keeps_the_service_name_and_adds_advice():
    message = "Weather service (Open-Meteo): rate limit reached (too many requests)."
    _title, text = gui.describe_error(RateLimitError(message))
    assert text.startswith(message)
    assert "Wait about a minute" in text


def test_rate_limited_analysis_shows_a_rate_limit_popup(app, window, monkeypatch):
    def limited(*args, **kwargs):
        raise RateLimitError("Elevation service (Open-Meteo): rate limit reached (too many requests).")

    monkeypatch.setattr(gui, "analyse_route", limited)
    window.start_input.set_place(PLACE_A)
    window.end_input.set_place(PLACE_B)
    window.on_analyse()
    settle(app, window)
    assert window.error_titles == ["Rate limit reached"]
    assert "Elevation service (Open-Meteo)" in window.errors[0]
    assert window.analyse_button.isEnabled()


def test_failed_place_search_shows_a_popup(app, window, monkeypatch):
    def limited(text, bias=None):
        raise RateLimitError("Place search (Photon): rate limit reached (too many requests).")

    popups = []
    monkeypatch.setattr(gui, "search_places", limited)
    monkeypatch.setattr(QMessageBox, "warning", lambda parent, title, text: popups.append((title, text)))
    window.start_input.combo.setEditText("alph")
    window.start_input.search()
    settle(app, window)
    assert [title for title, _text in popups] == ["Rate limit reached"]
    assert window.start_input.button.isEnabled()
