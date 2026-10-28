"""Offline tests: no network is used. Run from the project root with
    uv run python -m unittest discover -s tests -t .
"""
import os
import tempfile
import unittest
from unittest import mock

import analysis
import database
import physics
from api_handler import ApiError


def straight_east_route(points=60, step_deg=0.0005, slope_m_per_point=0.5):
    """A fake route going due east at latitude 11, climbing steadily."""
    coords = [[78.0 + i * step_deg, 11.0] for i in range(points)]
    elevations = {}
    for i, (lon, lat) in enumerate(coords):
        elevations[analysis.elevation_key(lat, lon)] = 300 + i * slope_m_per_point
    return coords, elevations


class PhysicsTests(unittest.TestCase):
    def test_gravity_is_zero_on_flat_and_negative_downhill(self):
        self.assertAlmostEqual(physics.gravitational_resistance(85, 0), 0)
        self.assertLess(physics.gravitational_resistance(85, -5), 0)

    def test_gravity_uphill_value(self):
        self.assertAlmostEqual(physics.gravitational_resistance(85, 5), 41.64, places=1)

    def test_rolling_resistance_surface_order(self):
        asphalt = physics.rolling_resistance(85, 0, "asphalt")
        dirt = physics.rolling_resistance(85, 0, "Dirt")  # also checks lowercasing
        self.assertGreater(dirt, asphalt)

    def test_unknown_surface_falls_back_to_default(self):
        self.assertAlmostEqual(physics.rolling_resistance(85, 0, "moon dust"),
                               physics.rolling_resistance(85, 0, "asphalt"))

    def test_angle_difference_wraps_around(self):
        self.assertEqual(physics.angle_difference(350, 10), -20)
        self.assertEqual(physics.angle_difference(10, 350), 20)

    def test_headwind_costs_more_than_tailwind(self):
        # riding east (90); wind FROM the east (90) is a headwind, FROM the west (270) a tailwind
        head = physics.aerodynamic_drag(6, 90, 3, 90)
        tail = physics.aerodynamic_drag(6, 90, 3, 270)
        self.assertGreater(head, tail)

    def test_crosswind_equals_no_wind(self):
        calm = physics.aerodynamic_drag(6, 90, 0, 0)
        cross = physics.aerodynamic_drag(6, 90, 5, 0)  # wind from the north, riding east
        self.assertAlmostEqual(calm, cross, places=6)

    def test_bearing_and_distance(self):
        self.assertAlmostEqual(physics.bearing(11, 78, 12, 78), 0.0, places=3)      # north
        self.assertAlmostEqual(physics.bearing(0, 78, 0, 79), 90.0, places=3)       # east
        self.assertAlmostEqual(physics.haversine_distance(0, 0, 0, 1), 111195, delta=50)


class ChunkTests(unittest.TestCase):
    def test_chunks_cover_the_whole_route(self):
        coords, elev = straight_east_route()
        chunks = analysis.build_chunks(coords, elev)
        total = sum(c["length"] for c in chunks)
        expected = sum(
            physics.haversine_distance(coords[i - 1][1], coords[i - 1][0], coords[i][1], coords[i][0])
            for i in range(1, len(coords)))
        self.assertAlmostEqual(total, expected, places=3)

    def test_gradient_matches_slope(self):
        coords, elev = straight_east_route()
        chunks = analysis.build_chunks(coords, elev)
        step_m = physics.haversine_distance(11, 78.0, 11, 78.0005)
        expected = 0.5 / step_m * 100
        for chunk in chunks:
            self.assertAlmostEqual(chunk["gradient"], expected, delta=0.05)

    def test_bearing_is_east(self):
        coords, elev = straight_east_route()
        for chunk in analysis.build_chunks(coords, elev):
            self.assertAlmostEqual(chunk["bearing"], 90.0, delta=0.5)


class ApiUsageTests(unittest.TestCase):
    """The free APIs count every point as a call, so analysis must ask for few points."""

    def test_boundaries_start_at_first_and_end_at_last_point(self):
        coords, _ = straight_east_route()
        boundaries = analysis.chunk_boundaries(coords)
        self.assertEqual(boundaries[0], 0)
        self.assertEqual(boundaries[-1], len(coords) - 1)
        self.assertEqual(boundaries, sorted(set(boundaries)))

    def test_far_fewer_elevation_points_than_route_points(self):
        coords = [[78.0 + i * 0.0005, 11.0] for i in range(1000)]  # about 54 km
        boundaries = analysis.chunk_boundaries(coords)
        self.assertLess(len(boundaries), len(coords) / 8)

    def test_only_boundary_points_are_sent_for_elevation(self):
        coords, elev = straight_east_route()
        start = {"display_name": "A, X", "lat": 11.0, "lon": 78.0}
        end = {"display_name": "B, X", "lat": 11.0, "lon": 78.03}
        sent = []

        def fake_get_elevations(points):
            sent.extend(points)
            return {analysis.elevation_key(lat, lon): 300.0 for lon, lat in points}

        with mock.patch.object(analysis, "load_cache", return_value=(None, None)), \
                mock.patch.object(analysis, "save_cache"), \
                mock.patch.object(analysis, "get_route", return_value=coords * 1), \
                mock.patch.object(analysis, "get_elevations", side_effect=fake_get_elevations):
            route, _, error = analysis.get_route_data(start, end, "key")
        self.assertIsNone(error)
        self.assertEqual(len(sent), len(analysis.chunk_boundaries(route)))
        self.assertLess(len(sent), len(route))

    def test_wind_is_looked_up_once_per_block_not_per_chunk(self):
        chunks = [{"lat": 11.0, "lon": 78.0 + i * 0.005, "length": 500.0} for i in range(24)]
        points, block_of_chunk = analysis.wind_blocks(chunks, spacing=5000)
        self.assertEqual(len(points), 3)  # 12 km -> blocks at 0, 5 and 10 km
        self.assertEqual(len(block_of_chunk), 24)
        self.assertEqual(block_of_chunk[:10], [0] * 10)
        self.assertEqual(block_of_chunk[10:20], [1] * 10)
        self.assertEqual(block_of_chunk[20:], [2] * 4)

    def test_cache_missing_heights_gives_clear_error_not_crash(self):
        coords, _ = straight_east_route()
        start = {"display_name": "A, X", "lat": 11.0, "lon": 78.0}
        end = {"display_name": "B, X", "lat": 11.0, "lon": 78.03}
        with mock.patch.object(analysis, "load_cache", return_value=(coords, {})):
            _, _, error = analysis.get_route_data(start, end, "key")
        self.assertIn("missing", error)


class DatabaseAndPipelineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.patches = [
            mock.patch.object(database, "DATA_DIR", database.Path(self.tmp.name)),
            mock.patch.object(database, "DB_PATH", os.path.join(self.tmp.name, "test.db")),
            mock.patch.object(analysis, "DATA_DIR", database.Path(self.tmp.name)),
            mock.patch.object(analysis, "CACHE_PATH", os.path.join(self.tmp.name, "cache.json")),
        ]
        for p in self.patches:
            p.start()
        database.create_tables()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def run_pipeline(self, surface="asphalt", wind=(3.0, 270.0), mass=85, speed=6):
        coords, elev = straight_east_route()
        start = {"display_name": "A, X", "lat": 11.0, "lon": 78.0}
        end = {"display_name": "B, X", "lat": 11.0, "lon": 78.03}
        with mock.patch.object(analysis, "load_cache", return_value=(coords, elev)), \
                mock.patch.object(analysis, "get_wind_data_multi",
                                  side_effect=lambda pts: [wind] * len(pts)):
            return analysis.analyse_route(start, end, mass, speed, surface)

    def test_full_pipeline_and_logging(self):
        summary, error = self.run_pipeline()
        self.assertIsNone(error)
        self.assertGreater(summary["energy"], 0)
        self.assertGreater(summary["time"], 0)
        conn = database.sqlite3.connect(database.DB_PATH)
        logged = conn.execute("SELECT COUNT(*) FROM segment_logs").fetchone()[0]
        runs = conn.execute("SELECT COUNT(DISTINCT logged_at) FROM segment_logs").fetchone()[0]
        conn.close()
        self.assertEqual(logged, len(summary["results"]))
        self.assertEqual(runs, 1)

    def test_rougher_surface_costs_more_energy(self):
        smooth, _ = self.run_pipeline(surface="asphalt")
        rough, _ = self.run_pipeline(surface="mud")
        self.assertGreater(rough["energy"], smooth["energy"])

    def test_local_report_overrides_surface_and_can_be_resolved(self):
        # report placed on the first chunk of the route
        database.insert_local_report("Test spot", 11.0, 78.0, "mud", "flooded")
        summary, _ = self.run_pipeline()
        self.assertGreater(summary["affected"], 0)
        self.assertEqual(summary["results"][0]["surface"], "mud")

        report_id = database.get_local_reports()[0]["id"]
        database.set_report_active(report_id, 0)  # resolved reports are kept but ignored
        summary, _ = self.run_pipeline()
        self.assertEqual(summary["affected"], 0)
        self.assertEqual(summary["results"][0]["surface"], "asphalt")
        self.assertEqual(len(database.get_local_reports()), 1)

    def test_same_start_and_end_is_rejected(self):
        place = {"display_name": "A, X", "lat": 11.0, "lon": 78.0}
        summary, error = analysis.analyse_route(place, dict(place), 85, 6, "asphalt")
        self.assertIsNone(summary)
        self.assertIn("same", error)

    def test_zero_speed_is_rejected(self):
        _, error = self.run_pipeline(speed=0)
        self.assertIsNotNone(error)

    def test_elevation_rate_limit_message_reaches_the_user(self):
        coords = [[78.0 + i * 0.0005, 11.0] for i in range(60)]
        start = {"display_name": "A, X", "lat": 11.0, "lon": 78.0}
        end = {"display_name": "B, X", "lat": 11.0, "lon": 78.03}
        message = "Elevation lookup failed. Open-Meteo returned 429: Hourly API request limit exceeded."
        with mock.patch.object(analysis, "load_cache", return_value=(None, None)), \
                mock.patch.object(analysis, "get_route", return_value=coords), \
                mock.patch.object(analysis, "get_elevations", side_effect=ApiError(message)):
            summary, error = analysis.analyse_route(start, end, 85, 6, "asphalt")
        self.assertIsNone(summary)
        self.assertEqual(error, message)

    def test_wind_api_error_message_reaches_the_user(self):
        coords, elev = straight_east_route()
        start = {"display_name": "A, X", "lat": 11.0, "lon": 78.0}
        end = {"display_name": "B, X", "lat": 11.0, "lon": 78.03}
        with mock.patch.object(analysis, "load_cache", return_value=(coords, elev)), \
                mock.patch.object(analysis, "get_wind_data_multi",
                                  side_effect=ApiError("Open-Meteo wind returned 429: busy")):
            summary, error = analysis.analyse_route(start, end, 85, 6, "asphalt")
        self.assertIsNone(summary)
        self.assertIn("429", error)

    def test_wind_failure_returns_error_not_crash(self):
        coords, elev = straight_east_route()
        start = {"display_name": "A, X", "lat": 11.0, "lon": 78.0}
        end = {"display_name": "B, X", "lat": 11.0, "lon": 78.03}
        with mock.patch.object(analysis, "load_cache", return_value=(coords, elev)), \
                mock.patch.object(analysis, "get_wind_data_multi", return_value=None):
            summary, error = analysis.analyse_route(start, end, 85, 6, "asphalt")
        self.assertIsNone(summary)
        self.assertEqual(error, "Wind lookup failed")


if __name__ == "__main__":
    unittest.main()
