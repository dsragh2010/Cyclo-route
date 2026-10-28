"""Tests for rate-limit handling. requests.get is replaced by fake responses,
so nothing here touches the network."""
import unittest
from unittest import mock

import api_handler
from api_handler import ApiError


class FakeResponse:
    def __init__(self, status_code=200, body=None):
        self.status_code = status_code
        self._body = body

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body


RATE_LIMITED = FakeResponse(429, {"error": True, "reason": "Hourly API request limit exceeded."})


def points(count):
    """[lon, lat] points; heights from different providers are easy to tell apart."""
    return [[78.0 + i * 0.001, 11.0] for i in range(count)]


def open_meteo_ok(url, params=None, **kwargs):
    count = len(params["latitude"].split(","))
    return FakeResponse(200, {"elevation": [100.0] * count})


def topo_ok(url, params=None, **kwargs):
    count = len(params["locations"].split("|"))
    return FakeResponse(200, {"results": [{"elevation": 200.0}] * count, "status": "OK"})


class ErrorMessageTests(unittest.TestCase):
    def test_reason_from_open_meteo_is_included(self):
        message = api_handler.explain_failure("Open-Meteo", RATE_LIMITED)
        self.assertIn("429", message)
        self.assertIn("Hourly API request limit exceeded", message)

    def test_429_without_body_still_gets_a_readable_message(self):
        message = api_handler.explain_failure("X", FakeResponse(429, None))
        self.assertIn("rate limit", message)

    def test_connection_error_becomes_api_error(self):
        with mock.patch.object(api_handler.requests, "get",
                               side_effect=api_handler.requests.exceptions.ConnectionError("down")):
            with self.assertRaises(ApiError):
                api_handler.request_json("Service", "http://x", {})


@mock.patch.object(api_handler.time, "sleep")
class ElevationTests(unittest.TestCase):
    def test_uses_open_meteo_first(self, _sleep):
        with mock.patch.object(api_handler.requests, "get", side_effect=open_meteo_ok) as get:
            result = api_handler.get_elevations(points(5))
        self.assertEqual(len(result), 5)
        self.assertTrue(all(h == 100.0 for h in result.values()))
        self.assertEqual(get.call_count, 1)

    def test_falls_back_to_opentopodata_on_429(self, _sleep):
        def fake_get(url, params=None, **kwargs):
            if "open-meteo" in url:
                return RATE_LIMITED
            return topo_ok(url, params)
        with mock.patch.object(api_handler.requests, "get", side_effect=fake_get):
            result = api_handler.get_elevations(points(5))
        self.assertTrue(all(h == 200.0 for h in result.values()))

    def test_never_mixes_providers_inside_one_route(self, _sleep):
        # 150 points = 2 batches. Open-Meteo answers batch 1 but refuses batch 2.
        # Every height must still come from ONE provider (the fallback, 200.0),
        # otherwise gradients at the batch border would be wrong.
        calls = {"open-meteo": 0}

        def fake_get(url, params=None, **kwargs):
            if "open-meteo" in url:
                calls["open-meteo"] += 1
                return open_meteo_ok(url, params) if calls["open-meteo"] == 1 else RATE_LIMITED
            return topo_ok(url, params)
        with mock.patch.object(api_handler.requests, "get", side_effect=fake_get):
            result = api_handler.get_elevations(points(150))
        self.assertEqual(len(result), 150)
        self.assertEqual(set(result.values()), {200.0})

    def test_all_providers_failing_explains_every_reason(self, _sleep):
        with mock.patch.object(api_handler.requests, "get", return_value=RATE_LIMITED):
            with self.assertRaises(ApiError) as caught:
                api_handler.get_elevations(points(5))
        message = str(caught.exception)
        self.assertIn("Open-Meteo", message)
        self.assertIn("OpenTopoData", message)
        self.assertIn("Hourly API request limit exceeded", message)

    def test_missing_height_triggers_fallback(self, _sleep):
        def fake_get(url, params=None, **kwargs):
            if "open-meteo" in url:
                count = len(params["latitude"].split(","))
                return FakeResponse(200, {"elevation": [None] + [100.0] * (count - 1)})
            return topo_ok(url, params)
        with mock.patch.object(api_handler.requests, "get", side_effect=fake_get):
            result = api_handler.get_elevations(points(4))
        self.assertEqual(set(result.values()), {200.0})


class WindTests(unittest.TestCase):
    def test_multi_point_answer_is_parsed(self):
        body = [{"current": {"wind_speed_10m": 3.0, "wind_direction_10m": 270}},
                {"current": {"wind_speed_10m": 4.0, "wind_direction_10m": 90}}]
        with mock.patch.object(api_handler.requests, "get", return_value=FakeResponse(200, body)):
            winds = api_handler.get_wind_data_multi([(11.0, 78.0), (11.1, 78.1)])
        self.assertEqual(winds, [(3.0, 270), (4.0, 90)])

    def test_single_point_answer_is_parsed(self):
        body = {"current": {"wind_speed_10m": 3.0, "wind_direction_10m": 270}}
        with mock.patch.object(api_handler.requests, "get", return_value=FakeResponse(200, body)):
            self.assertEqual(api_handler.get_wind_data_multi([(11.0, 78.0)]), [(3.0, 270)])

    def test_429_raises_api_error_with_reason(self):
        with mock.patch.object(api_handler.requests, "get", return_value=RATE_LIMITED):
            with self.assertRaises(ApiError) as caught:
                api_handler.get_wind_data_multi([(11.0, 78.0)])
        self.assertIn("Hourly API request limit exceeded", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
