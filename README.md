# CycloRoute

CycloRoute is a small Class 11 CBSE Computer Science project made with Python and PySide6. Enter a cycling distance, the total mass of the rider and bike, the average speed, and the uphill gradient. The app estimates the ride time and the energy needed to climb.

This project is for learning. It uses variables, arithmetic, a function, a class, and a simple graphical user interface. The result is only an estimate, not a navigation or training tool.

## Run the app

Install [uv](https://docs.astral.sh/uv/), open a terminal in the project folder, and run:

```text
uv sync
uv run main.py
```

## Development on Oracle Linux

Oracle Linux 10.2 and 10.3 were used as development environments for this project. The same Python and PySide6 code runs on both versions; it does not depend on Oracle Linux-specific features. In a terminal on either system, `uv sync` installs the project dependencies, `uv run main.py` starts the app, and `uv run pytest` runs the tests. A graphical desktop session is needed to see the app window.

## How the calculation works

The program first changes distance from kilometres to metres and speed from kilometres per hour to metres per second. It then uses these formulas:

- Time in seconds = distance in metres ÷ speed in metres per second
- Height climbed in metres = distance in metres × gradient ÷ 100
- Climbing energy in joules = mass in kilograms × 9.81 × height climbed

The app shows time in minutes and energy in kilojoules. The estimate does not include wind, road surface, traffic, or downhill energy.

## How the program works

1. `main.py` opens the PySide6 application and shows the main window.
2. The Calculate button runs the `calculate` function, which reads the four values and calls `estimate_ride`.
3. `estimate_ride` applies the formulas and returns the time and energy. The window shows the answers in minutes and kilojoules.

## Viva questions

- **What does the project do?** It estimates cycling time and the energy needed to ride uphill.
- **Why convert the units?** The formulas use metres, seconds, and kilograms, so kilometres and kilometres per hour must be converted first.
- **What does the Calculate button do?** Its click runs the `calculate` function, which reads the inputs, calls `estimate_ride`, and updates the result labels.
- **Why is gravity 9.81?** It is the approximate acceleration due to gravity on Earth, in metres per second squared.
- **What are the limitations?** The estimate assumes a steady speed and gradient, and does not include wind, friction, traffic, or the cyclist's efficiency.

## Project files

- `main.py` starts the PySide6 application.
- `main.py` contains the window and the ride-time and climbing-energy calculation.
- `tests/` contains small checks for the calculation and the window.

Run the tests with:

```text
uv run pytest
```