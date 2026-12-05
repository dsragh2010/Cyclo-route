"""Tests for explainable, pure route ranking."""
import pytest

from cycloroute import ranking


def route(name, time_s, energy_j, climb_m=0.0, distance_m=1000.0):
    """Create the comparison metrics expected from an alternative analysis."""
    return {
        "route_name": name,
        "time_s": time_s,
        "energy_j": energy_j,
        "total_climb_m": climb_m,
        "distance_m": distance_m,
    }


def test_normalisation_uses_min_max_and_equal_metric_is_zero():
    assert ranking._normalise(5.0, 5.0, 15.0) == 0.0
    assert ranking._normalise(10.0, 5.0, 15.0) == 0.5
    assert ranking._normalise(15.0, 5.0, 15.0) == 1.0
    assert ranking._normalise(8.0, 8.0, 8.0) == 0.0


def test_score_uses_equal_time_and_energy_weights():
    ranked = ranking.rank_routes(
        [
            route("short", 60.0, 100.0),
            route("long", 120.0, 300.0),
            route("middle", 90.0, 200.0),
        ]
    )
    by_name = {item["route_name"]: item for item in ranked}
    assert by_name["short"]["score"] == 0.0
    assert by_name["middle"]["score"] == 0.5
    assert by_name["long"]["score"] == 1.0


def test_ties_break_by_energy_then_time_and_keep_stable_order():
    results = [
        route("high energy", 0.0, 10.0),
        route("low energy", 10.0, 0.0),
        route("stable tie", 10.0, 0.0),
        route("best", 0.0, 0.0),
    ]
    ranked = ranking.rank_routes(results)
    assert [item["route_name"] for item in ranked] == [
        "best",
        "low energy",
        "stable tie",
        "high energy",
    ]
    same = ranking.rank_routes([route("first", 10.0, 10.0), route("second", 10.0, 10.0)])
    assert [item["route_name"] for item in same] == ["first", "second"]


def test_equal_metrics_rank_stably_with_zero_scores():
    ranked = ranking.rank_routes([route("first", 30.0, 500.0), route("second", 30.0, 500.0)])
    assert [item["score"] for item in ranked] == [0.0, 0.0]
    assert [item["rank"] for item in ranked] == [1, 2]


def test_single_route_has_required_reason():
    ranked = ranking.rank_routes([route("only", 60.0, 10000.0)])
    assert ranked[0]["rank"] == 1
    assert ranked[0]["reason"] == "Only one route was found."


def test_reason_helpers_build_best_and_comparison_sentences():
    best = route("best", 60.0, 10000.0, 5.0)
    other = route("other", 120.0, 15000.0, 12.0)
    assert ranking._best_reason(best) == "Best balance: 10.0 kJ, 1.0 min, and 5 m of climbing."
    assert ranking._comparison_reason(other, best) == (
        "Compared with the best route: +50% energy, +1.0 min, and +7.0 m climbing."
    )
    assert ranking._signed_delta(1.0, 2.0, "min") == "−1.0 min"
    assert ranking._energy_difference(0.0, 0.0) == "0% energy"
    assert ranking._energy_difference(2.0, 0.0) == "+2.0 kJ energy against a zero-energy best route"


def test_rank_routes_does_not_change_input_results():
    original = route("A", 30.0, 500.0)
    result = ranking.rank_routes([original])[0]
    assert "rank" not in original
    assert result["route_name"] == "A"


def test_missing_metric_is_reported():
    with pytest.raises(ValueError, match="numeric time_s"):
        ranking.rank_routes([{"energy_j": 1.0, "total_climb_m": 0.0}])


def test_non_numeric_metric_is_reported():
    with pytest.raises(TypeError, match="non-numeric time_s"):
        ranking.rank_routes([route("invalid", "fast", 1.0)])
