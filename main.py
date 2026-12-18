import sys

from PySide6.QtWidgets import QApplication, QDoubleSpinBox, QFormLayout, QLabel, QMainWindow, QPushButton, QVBoxLayout, QWidget

GRAVITY = 9.81


def estimate_ride(distance_km, mass_kg, speed_kmh, gradient_percent):
    distance_m = distance_km * 1000
    speed_m_per_second = speed_kmh * 1000 / 3600
    height_m = distance_m * gradient_percent / 100
    time_seconds = distance_m / speed_m_per_second
    energy_joules = mass_kg * GRAVITY * height_m
    return time_seconds, energy_joules


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("CycloRoute")

        layout = QVBoxLayout()
        layout.addWidget(QLabel("Enter the trip details to estimate ride time and climbing energy."))

        form = QFormLayout()

        self.distance_input = QDoubleSpinBox()
        self.distance_input.setRange(0.1, 1000)
        self.distance_input.setDecimals(1)
        self.distance_input.setValue(5)
        self.distance_input.setSuffix(" km")
        form.addRow("Distance:", self.distance_input)

        self.mass_input = QDoubleSpinBox()
        self.mass_input.setRange(1, 300)
        self.mass_input.setDecimals(1)
        self.mass_input.setValue(80)
        self.mass_input.setSuffix(" kg")
        form.addRow("Rider and bike mass:", self.mass_input)

        self.speed_input = QDoubleSpinBox()
        self.speed_input.setRange(0.1, 100)
        self.speed_input.setDecimals(1)
        self.speed_input.setValue(25)
        self.speed_input.setSuffix(" km/h")
        form.addRow("Average speed:", self.speed_input)

        self.gradient_input = QDoubleSpinBox()
        self.gradient_input.setRange(0, 20)
        self.gradient_input.setDecimals(1)
        self.gradient_input.setValue(2)
        self.gradient_input.setSuffix(" %")
        form.addRow("Uphill gradient:", self.gradient_input)

        layout.addLayout(form)

        self.calculate_button = QPushButton("Calculate")
        self.calculate_button.clicked.connect(self.calculate)
        layout.addWidget(self.calculate_button)

        self.time_result = QLabel("Estimated time: —")
        self.energy_result = QLabel("Energy to climb: —")
        layout.addWidget(self.time_result)
        layout.addWidget(self.energy_result)
        layout.addWidget(QLabel("Climbing energy = mass × gravity × height gained."))

        window = QWidget()
        window.setLayout(layout)
        self.setCentralWidget(window)

    def calculate(self):
        time_seconds, energy_joules = estimate_ride(
            self.distance_input.value(),
            self.mass_input.value(),
            self.speed_input.value(),
            self.gradient_input.value(),
        )
        time_minutes = time_seconds / 60
        energy_kilojoules = energy_joules / 1000
        self.time_result.setText(f"Estimated time: {time_minutes:.1f} minutes")
        self.energy_result.setText(f"Energy to climb: {energy_kilojoules:.1f} kJ")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())