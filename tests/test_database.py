"""Tests for the database module."""

import sqlite3

import pytest

import database


def make_log_row(route_id, index=0, power=100.0, time_s=10.0):
    """Create a segment log row dict for testing."""
    return {
        "route_id": route_id,
        "chunk_index": index,
        "length": 500.0,
        "gradient": 1.0,
        "surface": "asphalt",
        "wind_speed": 2.0,
        "wind_direction": 90.0,
        "rider_mass": 85.0,
        "v_bike": 5.0,
        "force_gravity": 1.0,
        "force_rolling": 2.0,
        "force_aero": 3.0,
        "power": power,
        "time_s": time_s,
    }


@pytest.mark.usefixtures("temp_db")
def test_create_tables_is_safe_to_repeat():
    database.create_tables()
    database.create_tables()
    with database.get_connection() as conn:
        names = {row["name"] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"routes", "segments", "conditions", "local_knowledge", "segment_logs"} <= names


@pytest.mark.usefixtures("temp_db")
def test_get_or_create_route_does_not_duplicate():
    first = database.get_or_create_route("A to B", "A town", "B town")
    second = database.get_or_create_route("A to B", "A town", "B town")
    other = database.get_or_create_route("A to C", "A town", "C town")
    assert first == second
    assert other != first
    assert len(database.get_all_routes()) == 2


@pytest.mark.usefixtures("temp_db")
def test_segments_and_conditions():
    route_id = database.insert_route("r", "s", "e")
    segment_id = database.insert_segment(route_id, 500, 2.5, 90, "asphalt", 11.0, 78.0)
    database.insert_condition(segment_id, 4.0, 270)
    segments = database.get_segments_for_route(route_id)
    assert len(segments) == 1
    assert segments[0]["gradient"] == 2.5
    assert database.get_conditions_for_segment(segment_id)[0]["wind_speed"] == 4.0


@pytest.mark.usefixtures("temp_db")
def test_segment_logs_and_history():
    route_id = database.insert_route("r", "s", "e")
    rows = [make_log_row(route_id, i) for i in range(3)]
    run = database.insert_segment_logs(rows)
    assert run is not None
    history = database.get_run_history()
    assert len(history) == 1
    assert history[0]["chunks"] == 3
    assert history[0]["distance_m"] == 1500
    assert history[0]["energy_j"] == 3 * 100 * 10
    assert history[0]["route_name"] == "r"


@pytest.mark.usefixtures("temp_db")
def test_insert_segment_logs_is_all_or_nothing():
    route_id = database.insert_route("r", "s", "e")
    rows = [make_log_row(route_id, 0), make_log_row(route_id, 1)]
    del rows[1]["power"]  # second row is incomplete -> the whole batch must fail
    try:
        database.insert_segment_logs(rows)
    except Exception:  # noqa: BLE001, S110  # pylint: disable=broad-exception-caught
        pass
    else:
        # If no exception was raised, the batch should still be empty (rolled back)
        assert database.get_run_history() == []
        return
    assert database.get_run_history() == []


@pytest.mark.usefixtures("temp_db")
def test_empty_log_batch_does_nothing():
    assert database.insert_segment_logs([]) is None


@pytest.mark.usefixtures("temp_db")
def test_local_knowledge_active_flag():
    report_id = database.insert_local_knowledge("flooded", "waterlogged", 11.0, 78.0, 200)
    assert len(database.get_active_local_knowledge()) == 1
    database.set_local_knowledge_active(report_id, is_active=False)
    assert database.get_active_local_knowledge() == []
    assert len(database.get_all_local_knowledge()) == 1  # kept, not deleted
    database.set_local_knowledge_active(report_id, is_active=True)
    assert len(database.get_active_local_knowledge()) == 1


def test_old_local_knowledge_table_is_upgraded(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "old.db")
    conn = sqlite3.connect(tmp_path / "old.db")
    conn.executescript("""
        CREATE TABLE local_knowledge (
            id INTEGER PRIMARY KEY, segment_id INTEGER NOT NULL, note TEXT NOT NULL,
            reported_at TEXT NOT NULL, is_active INTEGER DEFAULT 1);
        INSERT INTO local_knowledge (segment_id, note, reported_at, is_active)
            VALUES (7, 'old flood report', '2026-10-01', 0);
    """)
    conn.commit()
    conn.close()

    database.create_tables()

    rows = database.get_all_local_knowledge()
    assert len(rows) == 1
    assert rows[0]["note"] == "old flood report"
    assert rows[0]["is_active"] == 0
    assert database.get_active_local_knowledge() == []
    database.insert_local_knowledge("new report", "potholes", 1.0, 2.0, 100)  # new columns work
    assert len(database.get_active_local_knowledge()) == 1


@pytest.mark.usefixtures("temp_db")
def test_export_logs_csv(tmp_path):
    route_id = database.insert_route("r", "s", "e")
    database.insert_segment_logs([make_log_row(route_id, i) for i in range(4)])
    target = tmp_path / "logs.csv"
    assert database.export_logs_csv(target) == 4
    assert target.read_text().splitlines()[0].startswith("id,route_id,chunk_index")


@pytest.mark.usefixtures("temp_db")
def test_get_segment_logs_for_run():
    route_id = database.insert_route("r", "s", "e")
    rows = [make_log_row(route_id, i, power=100 + i * 10, time_s=10.0) for i in range(5)]
    logged_at = database.insert_segment_logs(rows)
    # Add a second run for the same route to ensure only the correct run is returned
    rows2 = [make_log_row(route_id, i, power=200, time_s=5.0) for i in range(3)]
    database.insert_segment_logs(rows2)

    assert logged_at is not None
    chunks = database.get_segment_logs_for_run(route_id, logged_at)
    assert len(chunks) == 5
    assert chunks[0]["chunk_index"] == 0
    assert chunks[4]["chunk_index"] == 4
    assert chunks[0]["power"] == 100.0
    assert chunks[1]["power"] == 110.0
    # Empty result for non-existent timestamp
    assert database.get_segment_logs_for_run(route_id, "1970-01-01T00:00:00.000") == []
