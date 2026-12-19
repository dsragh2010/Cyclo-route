import sqlite3

import requests

from cycloroute import api
from cycloroute.models import Coordinate


class Response:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self.payload


def test_geocoder_falls_back_to_nominatim(monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        if "photon" in url:
            raise requests.ConnectionError("offline")
        return Response([{"lat": "12.9", "lon": "77.6"}])

    monkeypatch.setattr(api, "_session_get", fake_get)
    assert api.geocode("Bengaluru") == Coordinate(12.9, 77.6)
    assert len(calls) == 2


def test_place_search_returns_readable_photon_results(monkeypatch):
    payload = {
        "features": [
            {
                "properties": {"name": "Central Park", "city": "New York", "state": "New York", "country": "United States"},
                "geometry": {"coordinates": [-73.9654, 40.7829]},
            },
            {
                "properties": {"name": "Central Park", "city": "New York", "state": "New York", "country": "United States"},
                "geometry": {"coordinates": [-73.96, 40.78]},
            },
        ]
    }
    monkeypatch.setattr(api, "_session_get", lambda url, **kwargs: Response(payload))

    places = api.search_places("Central Park")

    assert places == [("Central Park, New York, United States", Coordinate(40.7829, -73.9654))]


def test_place_search_falls_back_to_nominatim(monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        if "photon" in url:
            raise requests.ConnectionError("offline")
        return Response([{"display_name": "Central Park, New York", "lat": "40.7829", "lon": "-73.9654"}])

    monkeypatch.setattr(api, "_session_get", fake_get)

    places = api.search_places("Central Park")

    assert places == [("Central Park, New York", Coordinate(40.7829, -73.9654))]
    assert len(calls) == 2


def test_place_search_returns_empty_list_when_neither_service_finds_places(monkeypatch):
    def fake_get(url, **kwargs):
        if "photon" in url:
            return Response({"features": []})
        return Response([])

    monkeypatch.setattr(api, "_session_get", fake_get)

    assert api.search_places("Unknown place") == []


def test_place_search_reports_failure_when_both_services_are_unavailable(monkeypatch):
    def fake_get(url, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(api, "_session_get", fake_get)

    try:
        api.search_places("Central Park")
    except api.ServiceError as exc:
        assert "Photon / Nominatim" in str(exc)
    else:
        raise AssertionError("unavailable place services should raise ServiceError")


def test_routing_falls_back_to_osrm_and_caps_routes(monkeypatch, tmp_path):
    calls = []
    payload = {
        "code": "Ok",
        "routes": [{"distance": 1000, "duration": 300, "geometry": {"coordinates": [[77.6, 12.9], [77.61, 12.91]]}}]
                  * 5,
    }

    def fake_get(url, **kwargs):
        calls.append(url)
        if "openstreetmap.de" in url:
            raise requests.Timeout("routing timeout")
        return Response(payload)

    monkeypatch.setattr(api, "_session_get", fake_get)
    cache_file = tmp_path / "cache.db"
    routes = api.get_routes(Coordinate(12.9, 77.6), Coordinate(12.91, 77.61), cache_file)

    assert len(calls) == 2
    assert len(routes) == api.MAX_ROUTES
    assert routes[0]["coordinates"][0] == Coordinate(12.9, 77.6)
    connection = sqlite3.connect(cache_file)
    saved_rows = connection.execute("SELECT COUNT(*) FROM route_cache").fetchone()[0]
    connection.close()
    assert saved_rows == 1

    def offline_get(url, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(api, "_session_get", offline_get)
    cached_routes = api.get_routes(Coordinate(12.9, 77.6), Coordinate(12.91, 77.61), cache_file)
    assert len(cached_routes) == api.MAX_ROUTES


def test_elevation_fallback_and_wind_failure(monkeypatch):
    calls = []

    def fake_get(url, **kwargs):
        calls.append(url)
        if "open-meteo.com/v1/elevation" in url:
            return Response({"elevation": [None]})
        if "opentopodata" in url:
            return Response({"results": [{"elevation": 42}]})
        raise requests.ConnectionError("weather offline")

    monkeypatch.setattr(api, "_session_get", fake_get)
    assert api.get_elevations([Coordinate(0, 0)]) == [42]
    assert api.get_wind(Coordinate(0, 0)) is None
    assert len(calls) == 3


def test_route_failure_names_both_services(monkeypatch, tmp_path):
    def fake_get(url, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(api, "_session_get", fake_get)
    try:
        api.get_routes(Coordinate(0, 0), Coordinate(1, 1), tmp_path / "routes.db")
    except api.ServiceError as exc:
        assert "OpenStreetMap Routing / OSRM" in str(exc)
    else:
        raise AssertionError("failed routing services should raise ServiceError")


def test_malformed_route_cache_entries_are_ignored():
    assert api._parse_routes({"code": "Ok", "routes": None}) == []
    assert api._parse_routes({"code": "Ok", "routes": [{"geometry": {"coordinates": []}}]}) == []