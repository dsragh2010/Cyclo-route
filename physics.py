"""Force and geometry calculations. Pure maths: no network, no database, no GUI."""

import math

EARTH_RADIUS_M = 6_371_000
GRAVITY = 9.81

# Rolling resistance coefficients (Crr): force = Crr * normal force.
# Lower = easier to roll. Keys are lowercase so lookups are case-insensitive.
SURFACE_CRR = {
    "asphalt": 0.004,
    "concrete": 0.005,
    "paving_stones": 0.008,
    "compacted": 0.008,
    "gravel": 0.012,
    "cobblestone": 0.015,
    "dirt": 0.015,
    "sand": 0.030,
    "grass": 0.035,
    "mud": 0.040,
    # Not offered in the surface dropdown; set by local-knowledge reports.
    "waterlogged": 0.015,
    "potholed": 0.010,
}
DEFAULT_CRR = 0.004  # used for any surface name we do not know

# The ten surfaces a user can pick in the GUI.
SURFACE_OPTIONS = [
    "asphalt",
    "concrete",
    "paving_stones",
    "cobblestone",
    "compacted",
    "gravel",
    "dirt",
    "sand",
    "grass",
    "mud",
]


def surface_crr(surface: str) -> float:
    """Crr for a surface name, falling back to DEFAULT_CRR for unknown names."""
    return SURFACE_CRR.get(str(surface).lower(), DEFAULT_CRR)


def gravitational_resistance(mass: float, gradient_percent: float, g: float = GRAVITY) -> float:
    """Force (N) of gravity along the slope. Positive uphill, negative downhill."""
    angle = math.atan(gradient_percent / 100)  # gradient is rise/run, so atan gives the angle
    return mass * g * math.sin(angle)


def rolling_resistance(mass: float, gradient_percent: float, surface: str, g: float = GRAVITY) -> float:
    """Force (N) from tyres deforming on the surface. Uses the component of weight pressing on the road."""
    angle = math.atan(gradient_percent / 100)
    return surface_crr(surface) * mass * g * math.cos(angle)


def angle_difference(from_angle: float, to_angle: float) -> float:
    """Signed gap between two compass angles, normalised to -180..180 degrees."""
    return (to_angle - from_angle + 180) % 360 - 180


def aerodynamic_drag(
    v_bike: float,
    travel_bearing: float,
    wind_speed: float,
    wind_direction: float,
    rho: float = 1.225,
    cd: float = 0.9,
    area: float = 0.4,
) -> float:
    """Aerodynamic drag force (N) on the rider.

    wind_direction follows the weather convention: the direction the wind blows FROM.
    We flip it by 180 degrees to get the direction it blows TOWARD, then project it onto
    the direction of travel with cos(phi). Only that along-the-road part changes the
    air speed the rider feels; the crosswind part is ignored (a simplification).

    v_rel * |v_rel| keeps the sign: a tailwind faster than the rider pushes (negative drag).
    """
    wind_toward = (wind_direction + 180) % 360
    phi = math.radians(angle_difference(travel_bearing, wind_toward))
    wind_along = wind_speed * math.cos(phi)  # positive = tailwind
    v_rel = v_bike - wind_along  # speed of the air relative to the rider
    return 0.5 * rho * cd * area * v_rel * abs(v_rel)


def haversine_distance(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Straight-line (great-circle) distance in metres between two lat/lon points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))  # atan2 stays accurate for tiny and huge distances
    return EARTH_RADIUS_M * c


def bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compass direction (0-360 degrees, 0 = north, 90 = east) from point 1 to point 2."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_lambda = math.radians(lon2 - lon1)
    east = math.sin(d_lambda) * math.cos(phi2)
    north = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(d_lambda)
    return (math.degrees(math.atan2(east, north)) + 360) % 360
