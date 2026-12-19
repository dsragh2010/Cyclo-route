import math

import pytest

from cycloroute.models import Coordinate
from cycloroute.physics import (
    aerodynamic_force,
    bearing_degrees,
    chunk_physics,
    gradient_angle,
    gravitational_force,
    haversine_distance,
    pedal_force,
    rolling_force,
)


def test_geometry_and_gradient_are_in_expected_units():
    distance = haversine_distance(Coordinate(0, 0), Coordinate(0, 1))

    assert distance == pytest.approx(111_195, rel=0.002)
    assert bearing_degrees(Coordinate(0, 0), Coordinate(1, 0)) == pytest.approx(0)
    assert gradient_angle(100, 10) == pytest.approx(math.atan2(10, 100))
    assert gradient_angle(0, 20) == 0


def test_force_components_and_wind_direction():
    angle = math.atan(0.05)
    assert gravitational_force(80, angle) > 0
    assert rolling_force(80, angle, "gravel") > rolling_force(80, angle, "asphalt")
    no_wind = aerodynamic_force(5, 0)
    headwind = aerodynamic_force(5, 0, 3, 0)
    tailwind = aerodynamic_force(5, 0, 3, 180)
    assert headwind > no_wind > tailwind


def test_downhill_assistance_clamps_pedal_force_and_zero_distance_power():
    assert pedal_force(-100, 5, -20) == 0
    values = chunk_physics(0, 80, 5, 0)
    assert values[4:] == (0, 0, 0)
    with pytest.raises(ValueError):
        chunk_physics(100, 80, 0, 0)
