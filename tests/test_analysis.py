"""Tests for the analysis module with faked network calls."""

import sqlite3
from typing import TYPE_CHECKING, cast

import pytest

import analysis
import api_handler
import database
import physics

if TYPE_CHECKING:
    from models import Place

STEP_DEG = 0.0008993  # about 100 m of longitude at the equator
START = {"display_name": "Start Town, Somewhere", "lat": 0.0, "lon": 0.0}


def straight_route(km):
    """A straight route due east along the equator, one point every ~100 m, as [lon, lat]."""
    count = int(km * 10)
    return [[i * STEP_DEG, 0.0] for i in range(count + 1)]


def end_for(route):
    lon, lat = route[-1]
    return {"display_name": "End Town, Somewhere", "lat": lat, "lon": lon}


@pytest.fixture
def fake_api(temp_db, monkeypatch):
    """Replace the network with a straight 5 km route, a constant 1 % climb and calm wind."""
    state = {"route": straight_route(5), "route_calls": 0, "wind": (0.0, 0.0)}

    def get_route(*args):
        state["route_calls"] += 1
        return state["route"]

    def get_elevations(points):
        first = points[0]
        return [0.01 * physics.haversine_distance(*first, *p) for p in points]  # 1 m per 100 m

    def get_wind(points):
        return [state["wind"]] * len(points)

    monkeypatch.setattr(api_handler, "get_route", get_route)
    monkeypatch.setattr(api_handler, "get_elevations", get_elevations)
    monkeypatch.setattr(api_handler, "get_wind_for_points", get_wind)
    return state


def run(fake_api, mass=85, v_bike=6, surface="asphalt", use_cache=True):
    end = end_for(fake_api["route"])
    return analysis.analyse_route(cast("Place", START), cast("Place", end), mass, v_bike, surface, use_cache=use_cache)


def test_totals_are_consistent(fake_api):
    result = run(fake_api)
    chunks = result["chunks"]
    assert 8 <= len(chunks) <= 11
    totals = result["totals"]
    assert totals["distance_m"] == pytest.approx(sum(c["length"] for c in chunks))
    assert totals["time_s"] == pytest.approx(totals["distance_m"] / 6)
    assert totals["energy_j"] == pytest.approx(totals["avg_power_w"] * totals["time_s"])
    assert totals["climb_m"] == pytest.approx(50, rel=0.05)
    assert all(c["gradient"] == pytest.approx(1.0, abs=0.05) for c in chunks)


def test_calm_wind_drag_matches_physics(fake_api):
    chunk = run(fake_api)["chunks"][0]
    assert chunk["force_aero"] == pytest.approx(0.5 * 1.225 * 0.9 * 0.4 * 6**2)


def test_headwind_costs_more_than_tailwind(fake_api):
    fake_api["wind"] = (5.0, 90.0)  # blows FROM the east while we ride east: headwind
    head = run(fake_api, use_cache=False)["totals"]["energy_j"]
    fake_api["wind"] = (5.0, 270.0)  # blows FROM the west: tailwind
    tail = run(fake_api, use_cache=False)["totals"]["energy_j"]
    assert head > tail


def test_results_are_logged_once_per_chunk(fake_api):
    result = run(fake_api)
    history = database.get_run_history()
    assert len(history) == 1
    assert history[0]["chunks"] == len(result["chunks"])
    assert len(database.get_all_routes()) == 1
    run(fake_api)  # same trip again: same route row, a second run
    assert len(database.get_all_routes()) == 1
    assert len(database.get_run_history()) == 2


def test_local_knowledge_slows_and_marks_chunks(fake_api):
    baseline = run(fake_api)
    mid = baseline["chunks"][len(baseline["chunks"]) // 2]
    database.insert_local_knowledge("knee-deep water", "waterlogged", mid["lat"], mid["lon"], 100)

    result = run(fake_api)
    affected = [c for c in result["chunks"] if c["notes"]]
    assert 1 <= len(affected) < len(result["chunks"])
    assert all(c["surface"] == "waterlogged" for c in affected)
    assert all(c["v_bike"] == pytest.approx(6 * 0.6) for c in affected)
    assert result["totals"]["time_s"] > baseline["totals"]["time_s"]

    report_id = int(database.get_all_local_knowledge()[0]["id"])  # type: ignore[call-overload]
    database.set_local_knowledge_active(report_id, is_active=False)  # marked resolved: no longer applies
    assert not any(c["notes"] for c in run(fake_api)["chunks"])


def test_local_knowledge_never_improves_a_bad_surface():
    chunk = {"lat": 0.0, "lon": 0.0, "length": 500}
    report = {"kind": "waterlogged", "lat": 0.0, "lon": 0.0, "radius_m": 50}
    surface, speed_factor, notes = analysis.apply_local_knowledge(chunk, [report], "mud")
    assert surface == "mud"
    assert speed_factor < 1
    assert notes


def test_far_away_report_is_ignored():
    chunk = {"lat": 0.0, "lon": 0.0, "length": 500}
    report = {"kind": "waterlogged", "lat": 1.0, "lon": 1.0, "radius_m": 100}
    assert analysis.apply_local_knowledge(chunk, [report], "asphalt") == ("asphalt", 1.0, [])


def test_route_cache_avoids_a_second_request(fake_api):
    run(fake_api)
    run(fake_api)
    assert fake_api["route_calls"] == 1
    run(fake_api, use_cache=False)
    assert fake_api["route_calls"] == 2


def test_corrupt_cache_file_is_ignored(fake_api):
    analysis.CACHE_PATH.write_text("{not json")
    assert run(fake_api)["chunks"]


def test_wind_failure_falls_back_to_calm(fake_api, monkeypatch):
    def broken(points):
        raise api_handler.RateLimitError("slow down")

    monkeypatch.setattr(api_handler, "get_wind_for_points", broken)
    result = run(fake_api)
    assert any("Wind data unavailable" in w for w in result["warnings"])
    assert result["chunks"][0]["wind_speed"] == 0


def test_database_failure_does_not_lose_results(fake_api, monkeypatch):
    def broken(rows):
        raise sqlite3.OperationalError("disk full")

    monkeypatch.setattr(database, "insert_segment_logs", broken)
    result = run(fake_api)
    assert result["chunks"]
    assert any("could not be saved" in w for w in result["warnings"])


def test_same_start_and_end_is_rejected(fake_api):
    fake_api["route"] = [[0.0, 0.0], [0.0001, 0.0]]
    with pytest.raises(ValueError, match="too close"):
        run(fake_api)


def test_bad_inputs(fake_api):
    with pytest.raises(ValueError, match="Mass and speed must be greater than zero"):
        run(fake_api, mass=0)
    with pytest.raises(ValueError, match="Please enter a start and a destination"):
        analysis.analyse_route("", "x", 85, 6)


def test_typed_text_is_resolved_by_search(fake_api, monkeypatch):
    seen = []

    def search(text, limit=5, bias=None):
        seen.append(text)
        return [START if text == "a" else end_for(fake_api["route"])]

    monkeypatch.setattr(api_handler, "search_places", search)
    result = analysis.analyse_route("a", "b", 85, 6)
    assert seen == ["a", "b"]
    assert result["chunks"]


def test_thin_points_keeps_the_last_point():
    points = [(float(i), 0.0) for i in range(10)]
    thinned = analysis.thin_points(points, 3)
    assert thinned[0] == points[0]
    assert thinned[-1] == points[-1]


def test_short_tail_is_merged_into_previous_chunk():
    segments = [analysis.build_segment((0.0, i * STEP_DEG), (0.0, (i + 1) * STEP_DEG)) for i in range(12)]
    chunks = analysis.build_chunks(segments)  # 1.2 km: two 500 m chunks plus a ~200 m tail
    assert len(chunks) == 2
    assert sum(c["length"] for c in chunks) == pytest.approx(sum(s["length"] for s in segments))


def test_fill_missing():
    filled, count = analysis.fill_missing([None, 5, None, 7])
    assert filled == [5, 5, 5, 7]
    assert count == 2
    with pytest.raises(api_handler.ApiError):
        analysis.fill_missing([None, None])


def test_wind_samples_one_per_five_km():
    chunks = [{"lat": 0.0, "lon": float(i), "length": 500.0} for i in range(24)]  # 12 km
    samples = analysis.assign_wind_samples(chunks)
    assert len(samples) == 3
    assert chunks[0]["wind_index"] == 0
    assert chunks[-1]["wind_index"] == 2


def test_cache_preserves_elevation_warning(fake_api, monkeypatch):
    """If the first run fills missing elevations, the cached second run must warn too."""
    elevations_called = 0

    def get_elevations(points):
        nonlocal elevations_called
        elevations_called += 1
        first = points[0]
        # Return None for every other point to simulate missing data
        values = []
        for i, p in enumerate(points):
            if i % 2 == 0:
                values.append(0.01 * physics.haversine_distance(*first, *p))
            else:
                values.append(None)  # type: ignore[arg-type]
        return values

    monkeypatch.setattr(api_handler, "get_elevations", get_elevations)

    end = end_for(fake_api["route"])
    result1 = analysis.analyse_route(cast("Place", START), cast("Place", end), 85, 6, "asphalt")
    assert any("elevation point" in w for w in result1["warnings"])
    # Second run uses the cache: elevation API is not called again
    result2 = analysis.analyse_route(cast("Place", START), cast("Place", end), 85, 6, "asphalt")
    assert elevations_called == 1  # cache hit, no new elevation call
    assert any("elevation point" in w for w in result2["warnings"])  # same warning re-emitted
