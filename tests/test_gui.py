"""Headless GUI test (no window is shown, no network is used)."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

import database
import gui

app = QApplication.instance() or QApplication([])


def wait_until(condition, timeout_ms=3000):
    loop = QEventLoop()
    elapsed = []

    def check():
        elapsed.append(1)
        if condition() or len(elapsed) * 20 > timeout_ms:
            loop.quit()

    timer = QTimer()
    timer.timeout.connect(check)
    timer.start(20)
    loop.exec()
    timer.stop()


FAKE_SUMMARY = {
    "results": [{"length": 500.0, "gradient": 2.0, "surface": "asphalt", "f_grav": 1.0,
                 "f_roll": 1.0, "f_aero": 1.0, "total_force": 3.0, "time": 83.0,
                 "energy": 1500.0}] * 3,
    "distance": 1500.0, "energy": 4500.0, "time": 249.0, "affected": 1,
}
PLACES = [{"display_name": "Salem, Tamil Nadu, India", "lat": 11.65, "lon": 78.16}]


class GuiTests(unittest.TestCase):
    def setUp(self):
        # each test gets its own empty database, so the real data/ folder is never touched
        self.tmp = tempfile.TemporaryDirectory()
        self.patches = [
            mock.patch.object(database, "DATA_DIR", Path(self.tmp.name)),
            mock.patch.object(database, "DB_PATH", os.path.join(self.tmp.name, "test.db")),
        ]
        for p in self.patches:
            p.start()
        database.create_tables()
        self.window = gui.MainWindow()

    def tearDown(self):
        for worker in list(self.window.workers):
            worker.wait()
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def test_surface_dropdown_has_all_surfaces(self):
        self.assertEqual(self.window.surface_box.count(), len(gui.SURFACE_CRR))

    def test_search_fills_dropdown_without_blocking(self):
        with mock.patch.object(gui, "geocode_fuzzy", return_value=PLACES):
            self.window.start_input.lineEdit().setText("Salm")
            with mock.patch.object(self.window.start_input, "showPopup"):
                self.window.search_places(self.window.start_input)
                wait_until(lambda: self.window.start_input.count() > 0)
        self.assertEqual(self.window.start_input.currentData(), PLACES[0])

    def test_analysis_runs_in_background_and_fills_results(self):
        self.window.start_input.addItem("A", PLACES[0])
        self.window.end_input.addItem("B", PLACES[0])
        with mock.patch.object(gui, "analyse_route", return_value=(FAKE_SUMMARY, None)):
            self.window.on_analyse()
            self.assertFalse(self.window.analyse_button.isEnabled())  # busy while running
            wait_until(lambda: self.window.table.rowCount() == 3)
        self.assertTrue(self.window.analyse_button.isEnabled())
        self.assertEqual(self.window.distance_value.text(), "1.5 km")
        self.assertIn("1 chunk", self.window.affected_label.text())

    def test_analysis_error_is_shown_and_button_recovers(self):
        self.window.start_input.addItem("A", PLACES[0])
        self.window.end_input.addItem("B", PLACES[0])
        with mock.patch.object(gui, "analyse_route", return_value=(None, "Wind lookup failed")), \
                mock.patch.object(gui.QMessageBox, "warning") as warning:
            self.window.on_analyse()
            wait_until(lambda: warning.called)
        self.assertTrue(self.window.analyse_button.isEnabled())
        self.assertEqual(warning.call_args[0][2], "Wind lookup failed")

    def test_crash_in_worker_is_reported(self):
        self.window.start_input.addItem("A", PLACES[0])
        self.window.end_input.addItem("B", PLACES[0])
        with mock.patch.object(gui, "analyse_route", side_effect=RuntimeError("boom")), \
                mock.patch.object(gui.QMessageBox, "critical") as critical:
            self.window.on_analyse()
            wait_until(lambda: critical.called)
        self.assertTrue(self.window.analyse_button.isEnabled())


if __name__ == "__main__":
    unittest.main()
