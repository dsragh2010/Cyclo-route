import sqlite3
from datetime import datetime
from pathlib import Path

# Anchor paths to this file, so the app works no matter which folder it is started from.
DATA_DIR = Path(__file__).resolve().parent / "data"
DB_PATH = str(DATA_DIR / "cycloroute.db")


def create_tables():
    """Create the data folder and every table if missing. Called once from main.py
    (not at import time, so importing this module has no side effects)."""
    DATA_DIR.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS routes (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            start_point TEXT NOT NULL,
            end_point TEXT NOT NULL
        )
    """)
    conn.execute("""CREATE TABLE IF NOT EXISTS segments (
    id INTEGER PRIMARY KEY,
    route_id INTEGER NOT NULL,
    length REAL NOT NULL,
    gradient REAL NOT NULL,
    bearing REAL NOT NULL,
    surface TEXT,
    lat REAL,
    lon REAL,
    FOREIGN KEY (route_id) REFERENCES routes(id)
    )
    """)
    conn.execute("""CREATE TABLE IF NOT EXISTS conditions (
    id INTEGER PRIMARY KEY,
    segment_id INTEGER NOT NULL,
    wind_speed REAL NOT NULL,
    wind_direction REAL NOT NULL,
    fetched_at TEXT NOT NULL,
    FOREIGN KEY (segment_id) REFERENCES segments(id)
    )
    """)
    conn.execute("""CREATE TABLE IF NOT EXISTS local_knowledge (
    id INTEGER PRIMARY KEY,
    segment_id INTEGER NOT NULL,
    note TEXT NOT NULL,
    reported_at TEXT NOT NULL,
    is_active INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (segment_id) REFERENCES segments(id)
    )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS segment_logs (
            id INTEGER PRIMARY KEY,
            route_id INTEGER NOT NULL,
            chunk_index INTEGER NOT NULL,
            length REAL NOT NULL,
            gradient REAL NOT NULL,
            surface TEXT NOT NULL,
            wind_speed REAL,
            wind_direction REAL,
            rider_mass REAL NOT NULL,
            v_bike REAL NOT NULL,
            force_gravity REAL,
            force_rolling REAL,
            force_aero REAL,
            power REAL,
            time_s REAL,
            logged_at TEXT NOT NULL,
            FOREIGN KEY (route_id) REFERENCES routes(id)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS local_reports (
            id INTEGER PRIMARY KEY,
            label TEXT NOT NULL,
            lat REAL NOT NULL,
            lon REAL NOT NULL,
            surface TEXT NOT NULL,
            note TEXT,
            reported_at TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1
        )
    """)
    conn.commit()
    conn.close()


def insert_route(name, start_point, end_point):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.execute(                      # changed: keep the cursor
        "INSERT INTO routes (name, start_point, end_point) VALUES (?, ?, ?)",
        (name, start_point, end_point)
    )
    route_id = cursor.lastrowid                 # new: id SQLite just generated
    conn.commit()
    conn.close()
    return route_id                             # new: hand it back to the caller


def insert_segment(route_id, length, gradient, bearing, surface):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO segments ( route_id, length, gradient, bearing, surface) VALUES ( ?, ?, ? , ? , ?)",
        ( route_id, length, gradient, bearing, surface)
    )
    conn.commit()
    conn.close()


def insert_condition(segment_id, wind_speed, wind_direction, fetched_at):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO conditions(segment_id, wind_speed, wind_direction, fetched_at) VALUES ( ?, ?, ?, ?)",
        (segment_id, wind_speed, wind_direction, fetched_at)
    )
    conn.commit()
    conn.close()


def insert_local_knowledge(segment_id, note, reported_at, is_active):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO local_knowledge(segment_id, note, reported_at, is_active) VALUES ( ?, ?, ?, ?)",
        (segment_id, note, reported_at, is_active)

    )
    conn.commit()
    conn.close()

def insert_segment_logs(rows):
    logged_at = datetime.now().isoformat()
    full_rows = []
    for row in rows:
        full_rows.append(row + (logged_at,))

    conn = sqlite3.connect(DB_PATH)
    conn.executemany(
        """INSERT INTO segment_logs
           (route_id, chunk_index, length, gradient, surface, wind_speed,
            wind_direction, rider_mass, v_bike, force_gravity, force_rolling,
            force_aero, power, time_s, logged_at)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        full_rows
    )
    conn.commit()
    conn.close()


def get_all_routes():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.execute("SELECT * FROM routes")
    rows = cursor.fetchall()
    conn.close()
    return rows


def get_segments_for_route(route_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.execute(
        "SELECT * FROM segments WHERE route_id = ?",
        (route_id,)
    )
    rows = cursor.fetchall()
    conn.close()
    return rows

def get_conditions_for_segment(segment_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.execute(
        "SELECT * FROM conditions WHERE segment_id = ?",
        (segment_id,)
    )
    rows = cursor.fetchall()
    conn.close()
    return rows
def get_local_knowledge_for_segment(segment_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.execute(
        "SELECT * FROM local_knowledge WHERE segment_id = ?",
        (segment_id,)

    )
    rows = cursor.fetchall()
    conn.close()
    return rows
def insert_local_report(label, lat, lon, surface, note):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT INTO local_reports (label, lat, lon, surface, note, reported_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (label, lat, lon, surface, note, datetime.now().isoformat())
    )
    conn.commit()
    conn.close()


def get_local_reports(active_only=False):
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    query = "SELECT * FROM local_reports"
    if active_only:
        query += " WHERE is_active = 1"
    rows = [dict(row) for row in conn.execute(query).fetchall()]
    conn.close()
    return rows


def set_report_active(report_id, is_active):
    conn = sqlite3.connect(DB_PATH)
    conn.execute("UPDATE local_reports SET is_active = ? WHERE id = ?",
                 (is_active, report_id))
    conn.commit()
    conn.close()