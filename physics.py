import math

# Rolling resistance coefficient (Crr) per surface. Approximate textbook values:
# the real number also depends on tyre, pressure and surface condition.
# Keys are lowercase because rolling_resistance() lowercases its input.
SURFACE_CRR = {
    "asphalt": 0.004,
    "concrete": 0.005,
    "paved": 0.005,
    "compacted gravel": 0.006,
    "cobblestone": 0.010,
    "gravel": 0.008,
    "dirt": 0.012,
    "mud": 0.025,
    "grass": 0.020,
    "sand": 0.030,
}
DEFAULT_CRR = 0.004  # used when a surface name is not in SURFACE_CRR


def gravitational_resistance(mass, gradient_percent, g=9.81):
    """Force (N) of gravity along the slope. Negative on a downhill."""
    angle_rad = math.atan(gradient_percent / 100)
    g_resistance = mass * g * math.sin(angle_rad)
    return g_resistance


def rolling_resistance(mass, gradient_percent, surface, g=9.81):
    """Force (N) from tyre/surface friction. Unknown surfaces use DEFAULT_CRR."""
    surface = surface.lower()
    crr = SURFACE_CRR.get(surface, DEFAULT_CRR)
    angle_rad = math.atan(gradient_percent / 100)
    f_rolling = crr * mass * g * math.cos(angle_rad)
    return f_rolling


def angle_difference(bearing_deg, wind_direction):
    """Smallest signed gap between two compass angles, in -180..180 degrees."""
    diff = bearing_deg - wind_direction
    diff = (diff + 180) % 360 - 180
    return diff


def aerodynamic_drag(v_bike, bearing_deg, wind_speed, wind_direction,
                     rho=1.225, cd=0.9, area=0.4):
    """Air drag (N). Wind direction is meteorological ("blowing FROM"), so it is
    flipped 180 degrees, then projected onto the direction of travel with cos(phi)."""
    wind_blowing_toward = (wind_direction + 180) % 360
    phi = angle_difference(bearing_deg, wind_blowing_toward)
    wind_along_travel = wind_speed * math.cos(math.radians(phi))
    v_rel = v_bike - wind_along_travel
    f_drag = 0.5 * rho * cd * area * v_rel ** 2
    return f_drag


def haversine_distance(lat1, lon1, lat2, lon2):
    """Straight-line distance in metres between two lat/lon points."""
    lat1_rad = math.radians(lat1)
    lon1_rad = math.radians(lon1)
    lat2_rad = math.radians(lat2)
    lon2_rad = math.radians(lon2)
    dlat = lat2_rad - lat1_rad
    dlon = lon2_rad - lon1_rad

    a = (math.sin(dlat / 2) ** 2
         + math.cos(lat1_rad) * math.cos(lat2_rad) * math.sin(dlon / 2) ** 2)
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

    earth_radius = 6371000  # meters
    distance = earth_radius * c
    return distance


def bearing(lat1, lon1, lat2, lon2):
    """Compass bearing (0-360 degrees, 0 = north) from point 1 to point 2."""
    lat1_rad = math.radians(lat1)
    lat2_rad = math.radians(lat2)
    dlon = math.radians(lon2 - lon1)

    x = math.cos(lat2_rad) * math.sin(dlon)
    y = (math.cos(lat1_rad) * math.sin(lat2_rad)
         - math.sin(lat1_rad) * math.cos(lat2_rad) * math.cos(dlon))

    initial_bearing_rad = math.atan2(x, y)
    initial_bearing_deg = math.degrees(initial_bearing_rad)
    compass_bearing = (initial_bearing_deg + 360) % 360
    return compass_bearing