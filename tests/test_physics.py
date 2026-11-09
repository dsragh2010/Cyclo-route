"""Tests for the physics module formulas and constants."""

import math

import pytest

import config
import physics


def test_gravity_uphill_downhill_flat():
    expected = 85 * 9.81 * 0.05 / math.sqrt(1 + 0.05**2)  # sin(atan(x)) = x / sqrt(1 + x^2)
    assert physics.gravitational_resistance(85, 5) == pytest.approx(expected)
    assert physics.gravitational_resistance(85, -5) == pytest.approx(-expected)
    assert physics.gravitational_resistance(85, 0) == 0


def test_rolling_resistance_flat_asphalt():
    assert physics.rolling_resistance(85, 0, "asphalt") == pytest.approx(0.004 * 85 * 9.81)


def test_rolling_resistance_unknown_surface_uses_default_and_ignores_case():
    assert physics.rolling_resistance(85, 0, "moon dust") == physics.rolling_resistance(85, 0, "asphalt")
    assert physics.rolling_resistance(85, 0, "GRAVEL") == physics.rolling_resistance(85, 0, "gravel")


def test_rougher_surface_costs_more():
    assert physics.rolling_resistance(85, 0, "gravel") > physics.rolling_resistance(85, 0, "asphalt")


def test_angle_difference_wraps_around_north():
    assert physics.angle_difference(350, 10) == pytest.approx(20)
    assert physics.angle_difference(10, 350) == pytest.approx(-20)
    assert physics.angle_difference(90, 90) == 0


def test_aero_tailwind():
    # Riding east at 8 m/s, wind from the west (270) at 3 m/s -> air speed 5 m/s.
    assert physics.aerodynamic_drag(8, 90, 3, 270) == pytest.approx(5.5125)


def test_aero_headwind():
    # Same wind but from the east: the air hits the rider at 11 m/s.
    assert physics.aerodynamic_drag(8, 90, 3, 90) == pytest.approx(0.2205 * 121)


def test_aero_pure_crosswind_changes_nothing():
    assert physics.aerodynamic_drag(8, 90, 3, 0) == pytest.approx(0.2205 * 64)


def test_aero_strong_tailwind_pushes_the_rider():
    assert physics.aerodynamic_drag(3, 90, 6, 270) < 0


def test_haversine():
    assert physics.haversine_distance(10, 20, 10, 20) == 0
    one_degree = physics.haversine_distance(0, 0, 1, 0)
    assert one_degree == pytest.approx(111_195, rel=1e-3)


def test_bearing_cardinal_directions():
    assert physics.bearing(0, 0, 1, 0) == pytest.approx(0)
    assert physics.bearing(0, 0, 0, 1) == pytest.approx(90)
    assert physics.bearing(1, 0, 0, 0) == pytest.approx(180)
    assert physics.bearing(0, 1, 0, 0) == pytest.approx(270)


def test_surface_options_all_in_crr():
    """Every surface the user can pick must have a Crr value."""
    for surface in physics.SURFACE_OPTIONS:
        assert surface in physics.SURFACE_CRR, f"Surface '{surface}' missing from SURFACE_CRR"

    # Every surface referenced by local-knowledge kinds must also exist
    for kind, effect in config.KNOWLEDGE_KINDS.items():
        surface = effect["surface"]
        assert surface in physics.SURFACE_CRR, f"Knowledge kind '{kind}' surface '{surface}' missing from SURFACE_CRR"
