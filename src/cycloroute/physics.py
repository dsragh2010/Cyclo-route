import math

EARTH_RADIUS_M = 6_371_000
GRAVITY = 9.81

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
    "waterlogged": 0.015,
    "potholed": 0.010,
}
DEFAULT_CRR = 0.004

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


def surface_crr(surface):
    return SURFACE_CRR.get(str(surface).lower(), DEFAULT_CRR)


def gravitational_resistance(mass, gradient_percent, g=GRAVITY):
    angle = math.atan(gradient_percent / 100)
    return mass * g * math.sin(angle)


def rolling_resistance(mass, gradient_percent, surface, g=GRAVITY):
    angle = math.atan(gradient_percent / 100)
    return surface_crr(surface) * mass * g * math.cos(angle)


def angle_difference(from_angle, to_angle):
    return (to_angle - from_angle + 180) % 360 - 180


def aerodynamic_drag(v_bike, travel_bearing, wind_speed, wind_direction, rho=1.225, cd=0.9, area=0.4):
    wind_toward = (wind_direction + 180) % 360
    phi = math.radians(angle_difference(travel_bearing, wind_toward))
    wind_along = wind_speed * math.cos(phi)
    v_rel = v_bike - wind_along
    return 0.5 * rho * cd * area * v_rel * abs(v_rel)


def haversine_distance(lat1, lon1, lat2, lon2):
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = math.sin(d_phi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return EARTH_RADIUS_M * c


def bearing(lat1, lon1, lat2, lon2):
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    d_lambda = math.radians(lon2 - lon1)
    east = math.sin(d_lambda) * math.cos(phi2)
    north = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(d_lambda)
    return (math.degrees(math.atan2(east, north)) + 360) % 360
