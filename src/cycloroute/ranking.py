"""Stable equal-weight route ranking with readable explanations."""

from __future__ import annotations

from cycloroute.models import RouteResult


def rank_routes(routes: list[RouteResult]) -> list[RouteResult]:
    if not routes:
        return []
    times = [route.total_time_s for route in routes]
    energies = [route.total_energy_j for route in routes]
    min_time, max_time = min(times), max(times)
    min_energy, max_energy = min(energies), max(energies)

    def normalize(value: float, low: float, high: float) -> float:
        return (value - low) / (high - low) if high > low else 0.0

    for route in routes:
        route.ranking_score = 0.5 * normalize(route.total_time_s, min_time, max_time) + 0.5 * normalize(
            route.total_energy_j, min_energy, max_energy
        )
    ordered = sorted(routes, key=lambda route: (route.ranking_score, route.total_energy_j, route.total_time_s))
    for position, route in enumerate(ordered, start=1):
        if position == 1:
            route.explanation = "Best balanced estimate for time and pedalling energy."
        else:
            route.explanation = (
                f"Ranked {position}; estimated {route.total_time_s / 60:.0f} min and "
                f"{route.total_energy_j / 1000:.0f} kJ of pedalling energy."
            )
    return ordered