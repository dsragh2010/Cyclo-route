def _normalize(value, lowest, highest):
    if highest <= lowest:
        return 0.0
    return (value - lowest) / (highest - lowest)


def _route_sort_values(route):
    return route.ranking_score, route.total_energy_j, route.total_time_s


def rank_routes(routes):
    if not routes:
        return []
    min_time = routes[0].total_time_s
    max_time = routes[0].total_time_s
    min_energy = routes[0].total_energy_j
    max_energy = routes[0].total_energy_j
    for route in routes:
        min_time = min(min_time, route.total_time_s)
        max_time = max(max_time, route.total_time_s)
        min_energy = min(min_energy, route.total_energy_j)
        max_energy = max(max_energy, route.total_energy_j)
    for route in routes:
        time_score = _normalize(route.total_time_s, min_time, max_time)
        energy_score = _normalize(route.total_energy_j, min_energy, max_energy)
        route.ranking_score = 0.5 * time_score + 0.5 * energy_score
    ordered = list(routes)
    ordered.sort(key=_route_sort_values)
    for position, route in enumerate(ordered, start=1):
        if position == 1:
            route.explanation = "Best balanced estimate for time and pedalling energy."
        else:
            route.explanation = f"Ranked {position}; estimated {route.total_time_s / 60:.0f} min and "
            route.explanation += f"{route.total_energy_j / 1000:.0f} kJ of pedalling energy."
    return ordered