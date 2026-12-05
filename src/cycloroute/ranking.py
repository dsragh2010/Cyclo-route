"""Small helpers for comparing route options."""

from collections.abc import Sequence
from typing import cast

from .models import RankedRouteResult

W_TIME = 0.5
W_ENERGY = 0.5


def _number(route: dict[str, object], key: str) -> float:
    """Read a route number and report a clear error if it is missing or invalid."""
    if key not in route:
        raise ValueError(f"Route result is missing numeric {key}.")
    value = route[key]
    if not isinstance(value, (int, float)):
        raise TypeError(f"Route result has non-numeric {key}.")
    return float(value)


def _normalise(value: float, minimum: float, maximum: float) -> float:
    """Put a value on a 0-to-1 scale so time and energy can be compared."""
    if maximum == minimum:
        return 0.0
    return (value - minimum) / (maximum - minimum)


def _signed_delta(value: float, baseline: float, unit: str) -> str:
    """Show a difference with a plus or minus sign in the comparison text."""
    delta = value - baseline
    if delta == 0:
        return f"0 {unit}"
    sign = "+" if delta > 0 else "−"
    return f"{sign}{abs(delta):.1f} {unit}"


def _energy_difference(route_energy: float, best_energy: float) -> str:
    """Show the energy change, using kJ if the best route uses no energy."""
    if best_energy == 0:
        if route_energy == 0:
            return "0% energy"
        return f"+{route_energy:.1f} kJ energy against a zero-energy best route"
    difference = (route_energy - best_energy) / best_energy * 100
    if difference == 0:
        return "0% energy"
    sign = "+" if difference > 0 else "−"
    return f"{sign}{abs(difference):.0f}% energy"


def _best_reason(route: dict[str, object]) -> str:
    """Write a short reason for why this route came first."""
    energy_kj = _number(route, "energy_j") / 1000
    time_min = _number(route, "time_s") / 60
    climb_m = _number(route, "total_climb_m")
    return f"Best balance: {energy_kj:.1f} kJ, {time_min:.1f} min, and {climb_m:.0f} m of climbing."


def _comparison_reason(route: dict[str, object], best: dict[str, object]) -> str:
    """Compare this route's results with the best one."""
    energy_text = _energy_difference(_number(route, "energy_j") / 1000, _number(best, "energy_j") / 1000)
    time_text = _signed_delta(_number(route, "time_s") / 60, _number(best, "time_s") / 60, "min")
    climb_text = _signed_delta(_number(route, "total_climb_m"), _number(best, "total_climb_m"), "m")
    return f"Compared with the best route: {energy_text}, {time_text}, and {climb_text} climbing."


def rank_routes(results: Sequence[dict[str, object]]) -> list[RankedRouteResult]:
    """Rank route copies by time and energy, then add a score and short reason."""
    if not results:
        return []

    times = [_number(route, "time_s") for route in results]
    energies = [_number(route, "energy_j") for route in results]
    minimum_time, maximum_time = min(times), max(times)
    minimum_energy, maximum_energy = min(energies), max(energies)

    scored: list[tuple[float, float, float, int, dict[str, object]]] = []
    for index, route in enumerate(results):
        time_s = times[index]
        energy_j = energies[index]
        score = W_TIME * _normalise(time_s, minimum_time, maximum_time) + W_ENERGY * _normalise(
            energy_j, minimum_energy, maximum_energy
        )
        scored.append((score, energy_j, time_s, index, dict(route)))

    scored.sort(key=lambda item: item[:4])
    best = scored[0][4]
    ranked: list[RankedRouteResult] = []
    for position, (score, _energy, _time, _index, route) in enumerate(scored, start=1):
        scored_route = cast(RankedRouteResult, route)
        scored_route["rank"] = position
        scored_route["score"] = score
        if len(scored) == 1:
            scored_route["reason"] = "Only one route was found."
        elif position == 1:
            scored_route["reason"] = _best_reason(route)
        else:
            scored_route["reason"] = _comparison_reason(route, best)
        ranked.append(scored_route)
    return ranked
