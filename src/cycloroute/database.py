import csv
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from cycloroute.config import REPORT_TYPES
from cycloroute.models import Report
from cycloroute.paths import get_paths
from cycloroute.security import secure_file


class Database:
    def __init__(self, path=None):
        if path:
            self.path = Path(path)
        else:
            self.path = get_paths().database
        self.initialize()

    def _connect(self):
        secure_file(self.path, create=True)
        connection = sqlite3.connect(self.path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self):
        with self._connect() as connection:
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    origin TEXT NOT NULL DEFAULT '',
                    destination TEXT NOT NULL DEFAULT '',
                    route_id TEXT NOT NULL,
                    route_name TEXT NOT NULL,
                    distance_m REAL NOT NULL,
                    climb_m REAL NOT NULL,
                    time_s REAL NOT NULL,
                    energy_j REAL NOT NULL,
                    ranking_score REAL NOT NULL DEFAULT 0,
                    explanation TEXT NOT NULL DEFAULT ''
                );
                CREATE TABLE IF NOT EXISTS segments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
                    chunk_index INTEGER NOT NULL,
                    distance_m REAL NOT NULL,
                    elevation_gain_m REAL NOT NULL,
                    gradient_rad REAL NOT NULL,
                    surface TEXT NOT NULL,
                    speed_mps REAL NOT NULL,
                    gravity_force_n REAL NOT NULL,
                    rolling_force_n REAL NOT NULL,
                    aerodynamic_force_n REAL NOT NULL,
                    pedal_force_n REAL NOT NULL,
                    time_s REAL NOT NULL,
                    energy_j REAL NOT NULL,
                    power_w REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS segments_run_id ON segments(run_id, chunk_index);
                CREATE TABLE IF NOT EXISTS reports (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    latitude REAL NOT NULL,
                    longitude REAL NOT NULL,
                    radius_m REAL NOT NULL,
                    report_type TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
            """)
        secure_file(self.path)

    def save_run(self, result, origin="", destination=""):
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            cursor = connection.execute(
                """INSERT INTO runs (created_at, origin, destination, route_id, route_name,
                   distance_m, climb_m, time_s, energy_j, ranking_score, explanation)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (now, origin, destination, result.route_id, result.name, result.total_distance_m,
                 result.total_climb_m, result.total_time_s, result.total_energy_j,
                 result.ranking_score, result.explanation),
            )
            run_id = int(cursor.lastrowid)
            segment_rows = []
            for item in result.chunks:
                segment_row = (
                    run_id, item.chunk.index, item.chunk.distance_m, item.chunk.elevation_gain_m,
                    item.chunk.gradient_rad, item.chunk.surface, item.chunk.speed_mps,
                    item.gravity_force_n, item.rolling_force_n, item.aerodynamic_force_n,
                    item.pedal_force_n, item.time_s, item.energy_j, item.power_w,
                )
                segment_rows.append(segment_row)
            connection.executemany(
                """INSERT INTO segments (run_id, chunk_index, distance_m, elevation_gain_m,
                   gradient_rad, surface, speed_mps, gravity_force_n, rolling_force_n,
                   aerodynamic_force_n, pedal_force_n, time_s, energy_j, power_w)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                segment_rows,
            )
        secure_file(self.path)
        return run_id

    def list_runs(self, limit=50):
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM runs ORDER BY id DESC LIMIT ?", (max(0, min(limit, 500)),))
            run_list = []
            for row in rows:
                run_list.append(dict(row))
            return run_list

    def load_chunks(self, run_id):
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM segments WHERE run_id = ? ORDER BY chunk_index", (run_id,))
            chunk_list = []
            for row in rows:
                chunk_list.append(dict(row))
            return chunk_list

    def export_csv(self, destination):
        destination = Path(destination)
        secure_file(destination, create=True)
        with self._connect() as connection:
            database_rows = connection.execute(
                """SELECT runs.id AS run_id, runs.created_at, runs.origin, runs.destination,
                   runs.route_name, segments.* FROM segments JOIN runs ON runs.id = segments.run_id
                   ORDER BY runs.id DESC, segments.chunk_index"""
            )
            rows = []
            for row in database_rows:
                rows.append(dict(row))
        if rows:
            try:
                import pandas as pd
                pd.DataFrame(rows).to_csv(destination, index=False)
            except ImportError:
                with destination.open("w", newline="", encoding="utf-8") as output:
                    writer = csv.DictWriter(output, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)
        else:
            with destination.open("w", newline="", encoding="utf-8") as output:
                output.write("run_id,created_at,origin,destination,route_name,chunk_index\n")
        if os.name == "posix":
            destination.chmod(0o600)
        secure_file(destination)
        return destination

    def add_report(self, latitude, longitude, radius_m, report_type, notes=""):
        report_type = report_type.strip().lower()
        if not -90 <= latitude <= 90 or not -180 <= longitude <= 180:
            raise ValueError("Report coordinates are outside valid latitude/longitude ranges")
        if not 10 <= radius_m <= 10_000:
            raise ValueError("Report radius must be between 10 m and 10 km")
        if report_type not in REPORT_TYPES:
            raise ValueError(f"Unknown road report type: {report_type}")
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO reports (latitude, longitude, radius_m, report_type, notes, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                (latitude, longitude, radius_m, report_type, notes.strip(), now),
            )
            report_id = int(cursor.lastrowid)
        return Report(report_id, latitude, longitude, radius_m, report_type, notes.strip(), now)

    def list_reports(self):
        with self._connect() as connection:
            rows = connection.execute("SELECT * FROM reports ORDER BY id DESC")
            reports = []
            for row in rows:
                report = Report(
                    row["id"], row["latitude"], row["longitude"], row["radius_m"],
                    row["report_type"], row["notes"], row["created_at"],
                )
                reports.append(report)
            return reports

    def delete_report(self, report_id):
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM reports WHERE id = ?", (report_id,))
            return cursor.rowcount > 0