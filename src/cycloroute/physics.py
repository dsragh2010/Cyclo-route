GRAVITY = 9.81


def estimate_ride(distance_km, mass_kg, speed_kmh, gradient_percent):
    if distance_km <= 0 or mass_kg <= 0 or speed_kmh <= 0:
        raise ValueError("Distance, mass, and speed must be greater than zero.")
    if gradient_percent < 0:
        raise ValueError("Gradient cannot be negative.")

    distance_m = distance_km * 1000
    speed_m_per_second = speed_kmh * 1000 / 3600
    height_m = distance_m * gradient_percent / 100
    time_seconds = distance_m / speed_m_per_second
    energy_joules = mass_kg * GRAVITY * height_m

    return time_seconds, energy_joules