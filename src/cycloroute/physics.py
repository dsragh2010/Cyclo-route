import math

from cycloroute.config import AIR_DENSITY, DRAG_COEFFICIENT, FRONTAL_AREA_M2, GRAVITY, ROLLING_RESISTANCE

EARTH_RADIUS_M = 6_371_000.0


def haversine_distance(first, second):
    first_latitude = math.radians(first.latitude)
    second_latitude = math.radians(second.latitude)
    latitude_difference = second_latitude - first_latitude
    longitude_difference = math.radians(second.longitude - first.longitude)
    part_one = math.sin(latitude_difference / 2) ** 2
    part_two = math.cos(first_latitude) * math.cos(second_latitude)
    part_two *= math.sin(longitude_difference / 2) ** 2
    value = part_one + part_two
    return 2 * EARTH_RADIUS_M * math.asin(min(1.0, math.sqrt(value)))


def bearing_degrees(first, second):
    first_latitude = math.radians(first.latitude)
    second_latitude = math.radians(second.latitude)
    longitude_difference = math.radians(second.longitude - first.longitude)
    y_value = math.sin(longitude_difference) * math.cos(second_latitude)
    x_value = math.cos(first_latitude) * math.sin(second_latitude)
    x_value -= math.sin(first_latitude) * math.cos(second_latitude) * math.cos(longitude_difference)
    return (math.degrees(math.atan2(y_value, x_value)) + 360) % 360


def gradient_angle(distance_m, elevation_gain_m):
    if distance_m <= 0:
        return 0.0
    return math.atan2(elevation_gain_m, distance_m)


def gravitational_force(mass_kg, angle_rad):
    return mass_kg * GRAVITY * math.sin(angle_rad)


def rolling_force(mass_kg, angle_rad, surface="asphalt"):
    coefficient = ROLLING_RESISTANCE.get(surface.lower(), ROLLING_RESISTANCE["asphalt"])
    return coefficient * mass_kg * GRAVITY * math.cos(angle_rad)


def aerodynamic_force(
    speed_mps,
    route_bearing_deg,
    wind_speed_mps=0.0,
    wind_direction_deg=0.0,
):
    angle = math.radians((wind_direction_deg - route_bearing_deg) % 360)
    wind_along_route = wind_speed_mps * math.cos(angle)
    relative_speed = speed_mps + wind_along_route
    return 0.5 * AIR_DENSITY * DRAG_COEFFICIENT * FRONTAL_AREA_M2 * relative_speed * abs(relative_speed)


def pedal_force(gravity_n, rolling_n, aerodynamic_n):
    return max(0.0, gravity_n + rolling_n + aerodynamic_n)


def chunk_physics(
    distance_m,
    mass_kg,
    speed_mps,
    angle_rad,
    surface="asphalt",
    route_bearing_deg=0.0,
    wind_speed_mps=0.0,
    wind_direction_deg=0.0,
):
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