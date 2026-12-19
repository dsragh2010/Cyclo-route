"""Pure geometry and cycling-physics calculations."""

from __future__ import annotations

import math

from cycloroute.config import AIR_DENSITY, DRAG_COEFFICIENT, FRONTAL_AREA_M2, GRAVITY, ROLLING_RESISTANCE
from cycloroute.models import Coordinate

EARTH_RADIUS_M = 6_371_000.0


def haversine_distance(a: Coordinate, b: Coordinate) -> float:
    lat1, lat2 = math.radians(a.latitude), math.radians(b.latitude)
    delta_lat = lat2 - lat1
    delta_lon = math.radians(b.longitude - a.longitude)
    value = math.sin(delta_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(value)))


def bearing_degrees(a: Coordinate, b: Coordinate) -> float:
    lat1, lat2 = math.radians(a.latitude), math.radians(b.latitude)
    delta_lon = math.radians(b.longitude - a.longitude)
    y = math.sin(delta_lon) * math.cos(lat2)
    x = math.cos(lat1) * math.sin(lat2) - math.sin(lat1) * math.cos(lat2) * math.cos(delta_lon)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def gradient_angle(distance_m: float, elevation_gain_m: float) -> float:
    if distance_m <= 0:
        return 0.0
    return math.atan2(elevation_gain_m, distance_m)


def gravitational_force(mass_kg: float, angle_rad: float) -> float:
    return mass_kg * GRAVITY * math.sin(angle_rad)


def rolling_force(mass_kg: float, angle_rad: float, surface: str = "asphalt") -> float:
    coefficient = ROLLING_RESISTANCE.get(surface.lower(), ROLLING_RESISTANCE["asphalt"])
    return coefficient * mass_kg * GRAVITY * math.cos(angle_rad)


def aerodynamic_force(
    speed_mps: float,
    route_bearing_deg: float,
    wind_speed_mps: float = 0.0,
    wind_direction_deg: float = 0.0,
) -> float:
    """Return signed drag; wind direction is the direction it comes from."""
    angle = math.radians((wind_direction_deg - route_bearing_deg) % 360)
    wind_along_route = wind_speed_mps * math.cos(angle)
    relative_speed = speed_mps + wind_along_route
    return 0.5 * AIR_DENSITY * DRAG_COEFFICIENT * FRONTAL_AREA_M2 * relative_speed * abs(relative_speed)


def pedal_force(gravity_n: float, rolling_n: float, aerodynamic_n: float) -> float:
    return max(0.0, gravity_n + rolling_n + aerodynamic_n)


def chunk_physics(
    distance_m: float,
    mass_kg: float,
    speed_mps: float,
    angle_rad: float,
    surface: str = "asphalt",
    route_bearing_deg: float = 0.0,
    wind_speed_mps: float = 0.0,
    wind_direction_deg: float = 0.0,
) -> tuple[float, float, float, float, float, float, float]:
    """Return forces, pedal force, time, energy, and average power for a chunk."""
    if distance_m < 0 or mass_kg < 0 or speed_mps <= 0:
        raise ValueError("distance and mass must be non-negative and speed must be positive")
    fg = gravitational_force(mass_kg, angle_rad)
    fr = rolling_force(mass_kg, angle_rad, surface)
    fa = aerodynamic_force(speed_mps, route_bearing_deg, wind_speed_mps, wind_direction_deg)
    fp = pedal_force(fg, fr, fa)
    time_s = distance_m / speed_mps
    energy_j = fp * distance_m
    power_w = energy_j / time_s if time_s else 0.0
    return fg, fr, fa, fp, time_s, energy_j, power_w