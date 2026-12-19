import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from cycloroute.database import Database
from cycloroute.gui import MainWindow
from cycloroute.models import Chunk, ChunkResult, Coordinate, RouteResult


def test_window_uses_mocked_analysis_and_persists_route(tmp_path):
    app = QApplication.instance() or QApplication([])
    chunk = Chunk(1, Coordinate(0, 0, 10), Coordinate(0, 0.004, 15), 444, 5, 0.01, "asphalt", 5)
    result = RouteResult(
        "route-1", "Harbour path", [chunk.start, chunk.end],
        [ChunkResult(chunk, 4, 10, 8, 22, 88, 1936, 22)], 444, 5, 88, 1936,
        explanation="Best balanced estimate for time and pedalling energy.",
    )
    database = Database(tmp_path / "gui.db")
    window = MainWindow(database, analyzer=lambda *args: [result])
    window.show()
    app.processEvents()
    assert window.isVisible()
    window.origin_input.setText("Harbour")
    window.destination_input.setText("Park")
    window.analyse_button.click()
    assert window._worker is not None
    assert window._worker.wait(3000)
    app.processEvents()

    assert window.tabs.count() == 3
    assert window.routes_table.rowCount() == 1
    assert window.routes_table.item(0, 0).text() == "Harbour path"
    assert window.chunks_table.rowCount() == 1
    assert database.list_runs()[0]["route_name"] == "Harbour path"
    window.close()