import time

import pytest
import requests

from cycloroute import api_handler, config


class FakeResponse:
    def __init__(self, status=200, payload=None):
        self.status_code = status
        self._payload = payload

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda seconds: None)


def fake_get(monkeypatch, handler):
    calls = []

    def get(url, params=None, headers=None, timeout=None):
        calls.append((url, params))
        return handler(url, params)

    monkeypatch.setattr(requests, "get", get)
    return calls


def test_geocode_location_parses_results(monkeypatch):
    payload = [{"display_name": "Salem, Tamil Nadu, India", "lat": "11.65", "lon": "78.16"}]
    fake_get(monkeypatch, lambda url, params: FakeResponse(200, payload))
    assert api_handler.geocode_location("Salem") == [
        {"display_name": "Salem, Tamil Nadu, India", "lat": 11.65, "lon": 78.16}
    ]


def test_geocode_fuzzy_builds_name_and_reads_lon_lat_order(monkeypatch):
    payload = {
        "features": [
            {
                "geometry": {"coordinates": [78.16, 11.65]},
                "properties": {"name": "Salem", "state": "Tamil Nadu", "country": "India"},
            }
        ]
    }
    fake_get(monkeypatch, lambda url, params: FakeResponse(200, payload))
    place = api_handler.geocode_fuzzy("Salm")[0]
    assert place == {"display_name": "Salem, Tamil Nadu, India", "lat": 11.65, "lon": 78.16}


def test_search_places_falls_back_to_exact_search(monkeypatch):
    def handler(url, params):
        if url == config.PHOTON_URL:
            return FakeResponse(200, {"features": []})
        return FakeResponse(200, [{"display_name": "X", "lat": "1", "lon": "2"}])

    fake_get(monkeypatch, handler)
    assert api_handler.search_places("x")[0]["display_name"] == "X"


def test_search_places_nothing_found(monkeypatch):
    def handler(url, params):
        return FakeResponse(200, {"features": []} if url == config.PHOTON_URL else [])

    fake_get(monkeypatch, handler)
    with pytest.raises(api_handler.PlaceNotFoundError):
        api_handler.search_places("zzzz")


def test_route_uses_lon_lat_order_and_returns_points(monkeypatch):
    payload = {"code": "Ok", "routes": [{"geometry": {"coordinates": [[78.1, 11.6], [78.2, 11.7]]}}]}
    calls = fake_get(monkeypatch, lambda url, params: FakeResponse(200, payload))
    assert api_handler.get_route(11.6, 78.1, 11.7, 78.2) == [[78.1, 11.6], [78.2, 11.7]]
    assert "78.1,11.6;78.2,11.7" in calls[0][0]


def test_route_falls_back_to_second_server(monkeypatch):
    good = {"code": "Ok", "routes": [{"geometry": {"coordinates": [[1, 2], [3, 4]]}}]}

    def handler(url, params):
        return FakeResponse(500) if url.startswith(config.ROUTING_SERVERS[0]) else FakeResponse(200, good)

    fake_get(monkeypatch, handler)
    assert api_handler.get_route(2, 1, 4, 3) == [[1, 2], [3, 4]]


def test_route_no_route_found(monkeypatch):
    fake_get(monkeypatch, lambda url, params: FakeResponse(200, {"code": "NoRoute"}))
    with pytest.raises(api_handler.ApiError, match="No cycling route"):
        api_handler.get_route(0, 0, 1, 1)


def test_routes_parses_alternatives_and_requests_limit(monkeypatch):
    routes = [
        {"geometry": {"coordinates": [[1, 2], [3, 4]]}},
        {"geometry": {"coordinates": [[1, 2], [3, 5]]}},
    ]
    calls = fake_get(monkeypatch, lambda _url, _params: FakeResponse(200, {"code": "Ok", "routes": routes}))
    assert api_handler.get_routes(2, 1, 4, 3) == [
        [[1, 2], [3, 4]],
        [[1, 2], [3, 5]],
    ]
    assert calls[0][1]["alternatives"] == api_handler.MAX_ROUTES


def test_routes_one_route_and_duplicate_removal(monkeypatch):
    coordinates = [[1, 2], [3, 4]]
    payload = {
        "code": "Ok",
        "routes": [
            {"geometry": {"coordinates": coordinates}},
            {"geometry": {"coordinates": coordinates.copy()}},
        ],
    }
    fake_get(monkeypatch, lambda _url, _params: FakeResponse(200, payload))
    assert api_handler.get_routes(2, 1, 4, 3) == [coordinates]


def test_routes_connection_error_is_preserved(monkeypatch):
    def offline(_url, _params):
        raise requests.exceptions.ConnectionError("down")

    fake_get(monkeypatch, offline)
    with pytest.raises(api_handler.NoInternetError):
        api_handler.get_routes(2, 1, 4, 3)


def test_routes_bad_status_tries_fallback_server(monkeypatch):
    coordinates = [[1, 2], [3, 4]]
    payload = {"code": "Ok", "routes": [{"geometry": {"coordinates": coordinates}}]}

    def handler(url, _params):
        if url.startswith(config.ROUTING_SERVERS[0]):
            return FakeResponse(400)
        return FakeResponse(200, payload)

    fake_get(monkeypatch, handler)
    assert api_handler.get_routes(2, 1, 4, 3) == [coordinates]


def test_elevations_are_batched_and_stay_in_order(monkeypatch):
    points = [(float(i) / 1000, 0.0) for i in range(250)]

    def handler(url, params):
        count = len(params["latitude"].split(","))
        start = round(float(params["latitude"].split(",")[0]) * 1000)
        return FakeResponse(200, {"elevation": [float(start + i) for i in range(count)]})

    calls = fake_get(monkeypatch, handler)
    result = api_handler.get_elevations(points)
    assert len(calls) == 3
    assert result == [float(i) for i in range(250)]


def test_elevations_fall_back_to_open_topo_data(monkeypatch):
    def handler(url, params):
        if url == config.OPEN_METEO_ELEVATION_URL:
            return FakeResponse(429)
        return FakeResponse(200, {"results": [{"elevation": 10.0}, {"elevation": None}]})

    fake_get(monkeypatch, handler)
    assert api_handler.get_elevations([(1.0, 1.0), (2.0, 2.0)]) == [10.0, None]


def test_wind_single_object_and_list(monkeypatch):
    one = {"current": {"wind_speed_10m": 3.0, "wind_direction_10m": 270}}
    fake_get(monkeypatch, lambda url, params: FakeResponse(200, one))
    assert api_handler.get_wind_data(11.0, 78.0) == (3.0, 270.0)
    many = [one, {"current": {"wind_speed_10m": 1.0, "wind_direction_10m": 90}}]
    fake_get(monkeypatch, lambda url, params: FakeResponse(200, many))
    assert api_handler.get_wind_for_points([(1.0, 1.0), (2.0, 2.0)]) == [(3.0, 270.0), (1.0, 90.0)]


def test_wind_missing_fields_is_an_api_error(monkeypatch):
    fake_get(monkeypatch, lambda url, params: FakeResponse(200, {"current": {}}))
    with pytest.raises(api_handler.ApiError):
        api_handler.get_wind_data(1.0, 1.0)


def test_rate_limit_retries_then_raises(monkeypatch):
    calls = fake_get(monkeypatch, lambda url, params: FakeResponse(429))
    with pytest.raises(api_handler.RateLimitError):
        api_handler.get_wind_data(1.0, 1.0)
    assert len(calls) == 3


def test_busy_server_recovers_on_retry(monkeypatch):
    answers = iter([FakeResponse(503), FakeResponse(200, {"current": {"wind_speed_10m": 2, "wind_direction_10m": 5}})])
    fake_get(monkeypatch, lambda url, params: next(answers))
    assert api_handler.get_wind_data(1.0, 1.0) == (2.0, 5.0)


def test_no_internet_and_timeout_messages(monkeypatch):
    def offline(url, params):
        raise requests.exceptions.ConnectionError("down")

    fake_get(monkeypatch, offline)
    with pytest.raises(api_handler.NoInternetError):
        api_handler.get_wind_data(1.0, 1.0)

    def slow(url, params):
        raise requests.exceptions.ConnectTimeout("slow")

    fake_get(monkeypatch, slow)
    with pytest.raises(api_handler.ApiError, match="too long") as info:
        api_handler.get_wind_data(1.0, 1.0)
    assert not isinstance(info.value, api_handler.NoInternetError)


def test_unreadable_answer(monkeypatch):
    fake_get(monkeypatch, lambda url, params: FakeResponse(200, None))
    with pytest.raises(api_handler.ApiError, match="could not be read"):
        api_handler.get_wind_data(1.0, 1.0)


def test_rate_limit_message_names_the_service(monkeypatch):
    fake_get(monkeypatch, lambda url, params: FakeResponse(429))
    with pytest.raises(api_handler.RateLimitError) as info:
        api_handler.get_wind_data(1.0, 1.0)
    assert config.SERVICE_WEATHER in str(info.value)
    assert "rate limit reached" in str(info.value)


def test_both_elevation_services_rate_limited_names_both(monkeypatch):
    fake_get(monkeypatch, lambda url, params: FakeResponse(429))
    with pytest.raises(api_handler.RateLimitError) as info:
        api_handler.get_elevations([(1.0, 1.0), (2.0, 2.0)])
    assert config.SERVICE_ELEVATION in str(info.value)
    assert config.SERVICE_ELEVATION_BACKUP in str(info.value)


def test_mixed_elevation_failures_are_not_called_a_rate_limit(monkeypatch):
    def handler(url, params):
        return FakeResponse(429 if url == config.OPEN_METEO_ELEVATION_URL else 500)

    fake_get(monkeypatch, handler)
    with pytest.raises(api_handler.ApiError) as info:
        api_handler.get_elevations([(1.0, 1.0), (2.0, 2.0)])
    assert not isinstance(info.value, api_handler.RateLimitError)


def test_no_internet_during_backup_elevation_stays_a_no_internet_error(monkeypatch):
    def handler(url, params):
        if url == config.OPEN_METEO_ELEVATION_URL:
            return FakeResponse(500)
        raise requests.exceptions.ConnectionError("down")

    fake_get(monkeypatch, handler)
    with pytest.raises(api_handler.NoInternetError):
        api_handler.get_elevations([(1.0, 1.0), (2.0, 2.0)])


def test_geocode_location_skips_results_without_coordinates(monkeypatch):
    payload = [
        {"display_name": "No coordinates"},
        {"display_name": "Salem", "lat": "11.65", "lon": "78.16"},
    ]
    fake_get(monkeypatch, lambda url, params: FakeResponse(200, payload))
    assert api_handler.geocode_location("Salem") == [{"display_name": "Salem", "lat": 11.65, "lon": 78.16}]


def test_geocode_fuzzy_skips_features_without_coordinates(monkeypatch):
    payload = {
        "features": [
            {"geometry": {}, "properties": {"name": "Nowhere"}},
            {"geometry": {"coordinates": [78.16, 11.65]}, "properties": {"name": "Salem"}},
        ]
    }
    fake_get(monkeypatch, lambda url, params: FakeResponse(200, payload))
    assert api_handler.geocode_fuzzy("Salem") == [{"display_name": "Salem", "lat": 11.65, "lon": 78.16}]
