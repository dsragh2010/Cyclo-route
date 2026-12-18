import pytest

from main import estimate_ride


def test_estimate_ride_calculates_time_and_uphill_energy():
    time_seconds, energy_joules = estimate_ride(5, 80, 25, 2)

    assert time_seconds == pytest.approx(720)
    assert energy_joules == pytest.approx(80 * 9.81 * 100)


def test_flat_route_needs_no_uphill_energy():
    _, energy_joules = estimate_ride(5, 80, 25, 0)

    assert energy_joules == 0
