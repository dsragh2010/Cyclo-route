from cycloroute.models import RouteResult
from cycloroute.ranking import rank_routes


def route(name, time_s, energy_j):
    return RouteResult(name, name, [], total_time_s=time_s, total_energy_j=energy_j)


def test_routes_use_equal_weight_min_max_score_and_explanation():
    slower = route("long", 250, 100)
    faster = route("balanced", 100, 150)
    worst = route("slowest", 300, 200)

    ranked = rank_routes([slower, faster, worst])

    assert [item.name for item in ranked] == ["balanced", "long", "slowest"]
    assert ranked[0].ranking_score == 0.25
    assert ranked[0].explanation.startswith("Best balanced")
    assert "Ranked 2" in ranked[1].explanation


def test_single_route_and_zero_range_score_are_zero_and_ties_prefer_energy_then_time():
    lone = route("only", 120, 500)
    assert rank_routes([lone])[0].ranking_score == 0

    routes = [route("more-energy", 120, 900), route("less-energy", 120, 400)]
    assert rank_routes(routes)[0].name == "less-energy"
    assert rank_routes([]) == []