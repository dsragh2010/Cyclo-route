"""All SQLite reads and writes live here. Nothing else in the project talks to the database."""

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import pandas as pd

from models import LogRow

DATA_DIR = Path(__file__).resolve().parent / "data"
DB_PATH = DATA_DIR / "cycloroute.db"

DatabaseError = sqlite3.Error  # alias so callers import only database, not sqlite3

# Columns of local_knowledge, shared by the CREATE statement and the migration.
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


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    """Open a connection, commit if the block succeeds, roll back if it fails, always close."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # rows behave like dicts: row["name"]
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def now_text() -> str:
    """Return the current local time as text."""
    return datetime.now().isoformat(timespec="milliseconds")


def _rows_to_dicts(cursor: sqlite3.Cursor) -> list[dict[str, object]]:
    return [dict(row) for row in cursor.fetchall()]


# --------------------------------------------------------------------------- schema


def create_tables() -> None:
    """Create every table and upgrade older databases."""
    with get_connection() as conn:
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


def _column_names(conn: sqlite3.Connection, table: str) -> list[str]:
    return [row["name"] for row in conn.execute(f"PRAGMA table_info({table})")]


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, definition: str) -> None:
    """CREATE TABLE IF NOT EXISTS never changes an existing table, so add missing columns here."""
    if column not in _column_names(conn, table):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def _migrate_local_knowledge(conn: sqlite3.Connection) -> None:
    """Older databases have local_knowledge without lat/lon/radius/kind (and segment_id NOT NULL).

    SQLite cannot loosen a NOT NULL with ALTER, so we rebuild: rename, create new, copy, drop.
    """
    if "lat" in _column_names(conn, "local_knowledge"):
        return
    # Old rows may point at segments that no longer exist, so switch foreign-key checks off while
    # copying them (this PRAGMA only works outside a transaction, which is the case here).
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


# --------------------------------------------------------------------------- routes


def insert_route(name: str, start_point: str, end_point: str) -> int:
    """Insert a route row and return its new id."""
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO routes (name, start_point, end_point) VALUES (?, ?, ?)",
            (name, start_point, end_point),
        )
        rowid = cursor.lastrowid
        if rowid is None:
            raise RuntimeError("Failed to insert route: no row id returned")
        return rowid


def find_route(name: str, start_point: str, end_point: str) -> int | None:
    """Find a route by name and endpoints, returning its id or None."""
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id FROM routes WHERE name = ? AND start_point = ? AND end_point = ?",
            (name, start_point, end_point),
        ).fetchone()
    return row["id"] if row else None


def get_or_create_route(name: str, start_point: str, end_point: str) -> int:
    """Return the existing route id or create a new one."""
    existing = find_route(name, start_point, end_point)
    if existing is not None:
        return existing
    return insert_route(name, start_point, end_point)


def get_all_routes() -> list[dict[str, object]]:
    """Return every route row."""
    with get_connection() as conn:
        return _rows_to_dicts(conn.execute("SELECT * FROM routes ORDER BY id"))


# --------------------------------------------------------------------------- segments and conditions


def insert_segment(
    route_id: int,
    length: float,
    gradient: float,
    bearing_deg: float,
    surface: str,
    lat: float | None = None,
    lon: float | None = None,
) -> int:
    """Insert a segment row and return its new id."""
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO segments (route_id, length, gradient, bearing, surface, lat, lon) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (route_id, length, gradient, bearing_deg, surface, lat, lon),
        )
        rowid = cursor.lastrowid
        if rowid is None:
            raise RuntimeError("Failed to insert segment: no row id returned")
        return rowid


def get_segments_for_route(route_id: int) -> list[dict[str, object]]:
    """Return all segments for a route."""
    with get_connection() as conn:
        return _rows_to_dicts(conn.execute("SELECT * FROM segments WHERE route_id = ? ORDER BY id", (route_id,)))


def insert_condition(segment_id: int, wind_speed: float, wind_direction: float, fetched_at: str | None = None) -> int:
    """Insert a weather condition row."""
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO conditions (segment_id, wind_speed, wind_direction, fetched_at) VALUES (?, ?, ?, ?)",
            (segment_id, wind_speed, wind_direction, fetched_at or now_text()),
        )
        rowid = cursor.lastrowid
        if rowid is None:
            raise RuntimeError("Failed to insert condition: no row id returned")
        return rowid


def get_conditions_for_segment(segment_id: int) -> list[dict[str, object]]:
    """Return all conditions for a segment."""
    with get_connection() as conn:
        return _rows_to_dicts(
            conn.execute("SELECT * FROM conditions WHERE segment_id = ? ORDER BY fetched_at", (segment_id,))
        )


# --------------------------------------------------------------------------- local knowledge


def insert_local_knowledge(
    note: str, kind: str, lat: float, lon: float, radius_m: float, segment_id: int | None = None
) -> int:
    """Store a rider report about a place."""
    with get_connection() as conn:
        cursor = conn.execute(
            "INSERT INTO local_knowledge (segment_id, lat, lon, radius_m, kind, note, reported_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (segment_id, lat, lon, radius_m, kind, note, now_text()),
        )
        rowid = cursor.lastrowid
        if rowid is None:
            raise RuntimeError("Failed to insert local knowledge: no row id returned")
        return rowid


def get_all_local_knowledge() -> list[dict[str, object]]:
    """Return every local knowledge report, newest first."""
    with get_connection() as conn:
        return _rows_to_dicts(conn.execute("SELECT * FROM local_knowledge ORDER BY id DESC"))


def get_active_local_knowledge() -> list[dict[str, object]]:
    """Return active reports that have a location."""
    with get_connection() as conn:
        return _rows_to_dicts(
            conn.execute(
                "SELECT * FROM local_knowledge "
                "WHERE is_active = 1 AND lat IS NOT NULL AND lon IS NOT NULL AND radius_m IS NOT NULL"
            )
        )


def get_local_knowledge_for_segment(segment_id: int) -> list[dict[str, object]]:
    """Return reports tied to a specific segment."""
    with get_connection() as conn:
        return _rows_to_dicts(conn.execute("SELECT * FROM local_knowledge WHERE segment_id = ?", (segment_id,)))


def set_local_knowledge_active(report_id: int, *, is_active: bool) -> None:
    """Mark a report as active or resolved."""
    with get_connection() as conn:
        conn.execute(
            "UPDATE local_knowledge SET is_active = ? WHERE id = ?",
            (1 if is_active else 0, report_id),
        )


# --------------------------------------------------------------------------- segment logs


def insert_segment_logs(rows: list[LogRow], logged_at: str | None = None) -> str | None:
    """Save chunk log rows for one analysis run, all or nothing."""
    if not rows:
        return None
    logged_at = logged_at or now_text()
    # Only fixed column names are put into the SQL text; every value goes through a placeholder.
    columns = ", ".join(LOG_COLUMNS)
    placeholders = ", ".join(":" + name for name in LOG_COLUMNS)
    sql = f"INSERT INTO segment_logs ({columns}, logged_at) VALUES ({placeholders}, :logged_at)"
    params = []
    for row in rows:
        item = dict(row)
        item["logged_at"] = logged_at
        params.append(item)
    with get_connection() as conn:
        conn.executemany(sql, params)
    return logged_at


def get_run_history(limit: int = 50) -> list[dict[str, object]]:
    """Return one summary row per analysis run, newest first."""
    with get_connection() as conn:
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


def get_segment_logs_for_run(route_id: int, logged_at: str) -> list[dict[str, object]]:
    """Return chunk rows for one past analysis run."""
    with get_connection() as conn:
        return _rows_to_dicts(
            conn.execute(
                "SELECT * FROM segment_logs WHERE route_id = ? AND logged_at = ? ORDER BY chunk_index",
                (route_id, logged_at),
            )
        )


def export_logs_csv(path: str | os.PathLike[str]) -> int:
    """Export segment logs to a CSV file and return the row count."""
    with get_connection() as conn:
        frame = pd.read_sql_query("SELECT * FROM segment_logs ORDER BY id", conn)
    frame.to_csv(path, index=False)
    return len(frame)
