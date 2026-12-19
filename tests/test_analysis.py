import pytest

from cycloroute.analysis import analyse_route, split_route_into_chunks
from cycloroute.models import Coordinate, Report, Wind
from cycloroute.physics import haversine_distance


class StubServices:
    def __init__(self, elevations):
        self.elevations = elevations

    def get_elevations(self, coordinates):
        assert len(coordinates) == len(self.elevations)
        return self.elevations

    def get_wind(self, coordinate):
        return None


def test_route_chunking_approximates_chunk_size_and_skips_zero_length_segments():
    points = [Coordinate(0, 0), Coordinate(0, 0), Coordinate(0, 0.01)]
    chunks = split_route_into_chunks(points)

    assert len(chunks) == 3
    assert all(0 < chunk.distance_m <= 500 for chunk in chunks)
    assert sum(chunk.distance_m for chunk in chunks) == pytest.approx(haversine_distance(points[0], points[-1]))


def test_analysis_applies_local_reports_and_warns_when_wind_is_unavailable():
    route = {
        "route_id": "loop-a",
        "name": "Riverside",
        "coordinates": [Coordinate(0, 0), Coordinate(0, 0.009)],
    }
    report = Report(1, 0, 0.00225, 100, "waterlogging")
    result = analyse_route(route, mass_kg=80, speed_kmh=20, reports=[report], services=StubServices([10, 15, 20]))

    assert len(result.chunks) == 2
    assert result.chunks[0].chunk.surface == "mud"
    assert result.chunks[0].chunk.speed_mps < result.chunks[1].chunk.speed_mps
    assert result.total_climb_m == pytest.approx(10)
    assert result.total_distance_m == pytest.approx(1000, rel=0.03)
    assert result.warnings == ["Wind data unavailable; calm conditions assumed."]


def test_analysis_uses_supplied_wind_without_warning():
    route = {"coordinates": [Coordinate(0, 0), Coordinate(0, 0.002)]}
    result = analyse_route(route, services=StubServices([0, 0]), wind=Wind(2, 0))

    assert result.warnings == []
    assert result.chunks


def test_report_generator_is_applied_to_every_chunk():
    route = {"coordinates": [Coordinate(0, 0), Coordinate(0, 0.009)]}
    reports = iter([Report(1, 0, 0.0045, 1_000, "potholes")])
    result = analyse_route(route, reports=reports, services=StubServices([0, 0, 0]))

    assert len(result.chunks) == 2
    assert all(item.chunk.surface == "paved" for item in result.chunks)