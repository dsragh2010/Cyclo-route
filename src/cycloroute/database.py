import sqlite3
from datetime import datetime

import pandas as pd

from . import app_paths, private_files

DATA_DIR = app_paths.user_data_dir()
DB_PATH = DATA_DIR / "cycloroute.db"

DatabaseError = sqlite3.Error

LOCAL_KNOWLEDGE_COLUMNS = """
    id          INTEGER PRIMARY KEY,
    segment_id  INTEGER,
    lat         REAL,
    lon         REAL,
    radius_m    REAL,
    kind        TEXT NOT NULL DEFAULT 'waterlogged',
    note        TEXT NOT NULL,
    reported_at TEXT NOT NULL,
    is_active   INTEGER NOT NULL DEFAULT 1,
    FOREIGN KEY (segment_id) REFERENCES segments(id)
"""

LOG_COLUMNS = (
    "route_id",
    "chunk_index",
    "length",
    "gradient",
    "surface",
    "wind_speed",
    "wind_direction",
    "rider_mass",
    "v_bike",
    "force_gravity",
    "force_rolling",
    "force_aero",
    "power",
    "time_s",
)


def get_connection():
    if not private_files.ensure_private_directory(DB_PATH.parent):
        raise sqlite3.OperationalError(f"Refusing to use database directory {DB_PATH.parent}")
    if not private_files.ensure_private_file(DB_PATH):
        raise sqlite3.OperationalError(f"Refusing to use database file {DB_PATH}")
    for suffix in ("-journal", "-wal", "-shm"):
        sidecar = DB_PATH.with_name(DB_PATH.name + suffix)
        if not private_files.ensure_private_file(sidecar, create=False):
            raise sqlite3.OperationalError(f"Refusing to use database sidecar {sidecar}")
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def now_text():
    return datetime.now().isoformat(timespec="milliseconds")


def _rows_to_dicts(cursor):
    return [dict(row) for row in cursor.fetchall()]


def create_tables():
    """Create the tables and add columns that older databases are missing."""
    conn = get_connection()
    try:
        conn.executescript(f"""
            CREATE TABLE IF NOT EXISTS routes (
                id          INTEGER PRIMARY KEY,
                name        TEXT NOT NULL,
                start_point TEXT NOT NULL,
                end_point   TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS segments (
                id       INTEGER PRIMARY KEY,
                route_id INTEGER NOT NULL,
                length   REAL NOT NULL,
                gradient REAL NOT NULL,
                bearing  REAL NOT NULL,
                surface  TEXT NOT NULL,
                lat      REAL,
                lon      REAL,
                FOREIGN KEY (route_id) REFERENCES routes(id)
            );
            CREATE TABLE IF NOT EXISTS conditions (
                id             INTEGER PRIMARY KEY,
                segment_id     INTEGER NOT NULL,
                wind_speed     REAL NOT NULL,
                wind_direction REAL NOT NULL,
                fetched_at     TEXT NOT NULL,
                FOREIGN KEY (segment_id) REFERENCES segments(id)
            );
            CREATE TABLE IF NOT EXISTS local_knowledge ({LOCAL_KNOWLEDGE_COLUMNS});
            CREATE TABLE IF NOT EXISTS segment_logs (
                id             INTEGER PRIMARY KEY,
                route_id       INTEGER NOT NULL,
                chunk_index    INTEGER NOT NULL,
                length         REAL NOT NULL,
                gradient       REAL NOT NULL,
                surface        TEXT NOT NULL,
                wind_speed     REAL NOT NULL,
                wind_direction REAL NOT NULL,
                rider_mass     REAL NOT NULL,
                v_bike         REAL NOT NULL,
                force_gravity  REAL NOT NULL,
                force_rolling  REAL NOT NULL,
                force_aero     REAL NOT NULL,
                power          REAL NOT NULL,
                time_s         REAL NOT NULL,
                logged_at      TEXT NOT NULL,
                FOREIGN KEY (route_id) REFERENCES routes(id)
            );
            CREATE INDEX IF NOT EXISTS idx_logs_run ON segment_logs (route_id, logged_at);
        """)
        _ensure_column(conn, "segments", "lat", "REAL")
        _ensure_column(conn, "segments", "lon", "REAL")
        _migrate_local_knowledge(conn)
        conn.commit()
    finally:
        conn.close()


def _column_names(conn, table):
    return [row["name"] for row in conn.execute(f"PRAGMA table_info({table})")]


def _ensure_column(conn, table, column, definition):
    """Add a column that CREATE TABLE IF NOT EXISTS leaves unchanged."""
    if column not in _column_names(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _migrate_local_knowledge(conn):
    """Rebuild the old report table with its newer location fields."""
    if "lat" in _column_names(conn, "local_knowledge"):
        return
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        conn.executescript(
            f"""
            BEGIN;
            ALTER TABLE local_knowledge RENAME TO local_knowledge_old;
            CREATE TABLE local_knowledge ({LOCAL_KNOWLEDGE_COLUMNS});
            INSERT INTO local_knowledge (id, segment_id, note, reported_at, is_active)
                SELECT id, segment_id, note, reported_at, is_active FROM local_knowledge_old;
            DROP TABLE local_knowledge_old;
            COMMIT;
            """
        )
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def insert_route(name, start_point, end_point):
    conn = get_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO routes (name, start_point, end_point) VALUES (?, ?, ?)",
            (name, start_point, end_point),
        )
        rowid = cursor.lastrowid
        conn.commit()
        if rowid is None:
            raise RuntimeError("Failed to insert route: no row id returned")
        return rowid
    finally:
        conn.close()


def find_route(name, start_point, end_point):
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT id FROM routes WHERE name = ? AND start_point = ? AND end_point = ?",
            (name, start_point, end_point),
        ).fetchone()
    finally:
        conn.close()
    return row["id"] if row else None


def get_or_create_route(name, start_point, end_point):
    existing = find_route(name, start_point, end_point)
    if existing is not None:
        return existing
    return insert_route(name, start_point, end_point)


def get_all_routes():
    conn = get_connection()
    try:
        return _rows_to_dicts(conn.execute("SELECT * FROM routes ORDER BY id"))
    finally:
        conn.close()


def insert_segment(route_id, length, gradient, bearing_deg, surface, lat=None, lon=None):
    conn = get_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO segments (route_id, length, gradient, bearing, surface, lat, lon) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (route_id, length, gradient, bearing_deg, surface, lat, lon),
        )
        rowid = cursor.lastrowid
        conn.commit()
        if rowid is None:
            raise RuntimeError("Failed to insert segment: no row id returned")
        return rowid
    finally:
        conn.close()


def get_segments_for_route(route_id):
    conn = get_connection()
    try:
        return _rows_to_dicts(conn.execute("SELECT * FROM segments WHERE route_id = ? ORDER BY id", (route_id,)))
    finally:
        conn.close()


def insert_condition(segment_id, wind_speed, wind_direction, fetched_at=None):
    conn = get_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO conditions (segment_id, wind_speed, wind_direction, fetched_at) VALUES (?, ?, ?, ?)",
            (segment_id, wind_speed, wind_direction, fetched_at or now_text()),
        )
        rowid = cursor.lastrowid
        conn.commit()
        if rowid is None:
            raise RuntimeError("Failed to insert condition: no row id returned")
        return rowid
    finally:
        conn.close()


def get_conditions_for_segment(segment_id):
    conn = get_connection()
    try:
        return _rows_to_dicts(
            conn.execute("SELECT * FROM conditions WHERE segment_id = ? ORDER BY fetched_at", (segment_id,))
        )
    finally:
        conn.close()


def insert_local_knowledge(note, kind, lat, lon, radius_m, segment_id=None):
    conn = get_connection()
    try:
        cursor = conn.execute(
            "INSERT INTO local_knowledge (segment_id, lat, lon, radius_m, kind, note, reported_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (segment_id, lat, lon, radius_m, kind, note, now_text()),
        )
        rowid = cursor.lastrowid
        conn.commit()
        if rowid is None:
            raise RuntimeError("Failed to insert local knowledge: no row id returned")
        return rowid
    finally:
        conn.close()


def get_all_local_knowledge():
    conn = get_connection()
    try:
        return _rows_to_dicts(conn.execute("SELECT * FROM local_knowledge ORDER BY id DESC"))
    finally:
        conn.close()


def get_active_local_knowledge():
    conn = get_connection()
    try:
        return _rows_to_dicts(
            conn.execute(
                "SELECT * FROM local_knowledge "
                "WHERE is_active = 1 AND lat IS NOT NULL AND lon IS NOT NULL AND radius_m IS NOT NULL"
            )
        )
    finally:
        conn.close()


def get_local_knowledge_for_segment(segment_id):
    conn = get_connection()
    try:
        return _rows_to_dicts(conn.execute("SELECT * FROM local_knowledge WHERE segment_id = ?", (segment_id,)))
    finally:
        conn.close()


def set_local_knowledge_active(report_id, *, is_active):
    conn = get_connection()
    try:
        conn.execute(
            "UPDATE local_knowledge SET is_active = ? WHERE id = ?",
            (1 if is_active else 0, report_id),
        )
        conn.commit()
    finally:
        conn.close()


def insert_segment_logs(rows, logged_at=None):
    """Save all chunks from a run together, or save none if one fails."""
    if not rows:
        return None
    logged_at = logged_at or now_text()
    columns = ", ".join(LOG_COLUMNS)
    placeholders = ", ".join(":" + name for name in LOG_COLUMNS)
    sql = f"INSERT INTO segment_logs ({columns}, logged_at) VALUES ({placeholders}, :logged_at)"
    params = []
    for row in rows:
        item = dict(row)
        item["logged_at"] = logged_at
        params.append(item)
    conn = get_connection()
    try:
        conn.executemany(sql, params)
        conn.commit()
    finally:
        conn.close()
    return logged_at


def get_run_history(limit=50):
    conn = get_connection()
    try:
        return _rows_to_dicts(
            conn.execute(
                """
            SELECT l.logged_at,
                   l.route_id,
                   r.name                  AS route_name,
                   COUNT(*)                AS chunks,
                   SUM(l.length)           AS distance_m,
                   SUM(l.power * l.time_s) AS energy_j,
                   SUM(l.time_s)           AS time_s,
                   AVG(l.rider_mass)       AS rider_mass
            FROM segment_logs AS l
            LEFT JOIN routes AS r ON r.id = l.route_id
            GROUP BY l.route_id, l.logged_at
            ORDER BY l.logged_at DESC
            LIMIT ?
            """,
                (limit,),
            )
        )
    finally:
        conn.close()


def get_segment_logs_for_run(route_id, logged_at):
    conn = get_connection()
    try:
        return _rows_to_dicts(
            conn.execute(
                "SELECT * FROM segment_logs WHERE route_id = ? AND logged_at = ? ORDER BY chunk_index",
                (route_id, logged_at),
            )
        )
    finally:
        conn.close()


def export_logs_csv(path):
    conn = get_connection()
    try:
        frame = pd.read_sql_query("SELECT * FROM segment_logs ORDER BY id", conn)
    finally:
        conn.close()
    if not private_files.ensure_private_file(path, secure_parent=False):
        raise sqlite3.OperationalError(f"Refusing to export logs to {path}")
    frame.to_csv(path, index=False)
    return len(frame)
