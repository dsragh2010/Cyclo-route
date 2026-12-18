import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from cycloroute.gui import MainWindow


def test_window_calculates_and_shows_ride_estimates():
    app = QApplication.instance() or QApplication([])
    window = MainWindow()
    window.distance_input.setValue(5)
    window.mass_input.setValue(80)
    window.speed_input.setValue(25)
    window.gradient_input.setValue(2)

    window.calculate_button.click()
    app.processEvents()

    assert window.time_result.text() == "Estimated time: 12.0 minutes"
    assert window.energy_result.text() == "Energy to climb: 78.5 kJ"