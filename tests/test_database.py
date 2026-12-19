import csv
import os

import pytest

from cycloroute.database import Database
from cycloroute.models import Chunk, ChunkResult, Coordinate, RouteResult


def sample_result():
    chunk = Chunk(1, Coordinate(0, 0, 5), Coordinate(0, 0.004, 10), 444, 5, 0.01, "gravel", 5)
    segment = ChunkResult(chunk, 4, 10, 8, 22, 88, 1936, 22)
    return RouteResult("alt-1", "Parkway", [chunk.start, chunk.end], [segment], 444, 5, 88, 1936)


def test_save_list_load_export_and_private_permissions(tmp_path):
    database = Database(tmp_path / "CycloRoute" / "routes.db")
    run_id = database.save_run(sample_result(), "Start", "Finish")

    runs = database.list_runs()
    segments = database.load_chunks(run_id)
    destination = database.export_csv(tmp_path / "segments.csv")

    assert len(runs) == 1
    assert runs[0]["origin"] == "Start"
    assert segments[0]["surface"] == "gravel"
    with destination.open(newline="", encoding="utf-8") as source:
        assert next(csv.DictReader(source))["route_name"] == "Parkway"
    if os.name == "posix":
        assert (database.path.stat().st_mode & 0o777) == 0o600
        assert (database.path.parent.stat().st_mode & 0o777) == 0o700
        assert destination.stat().st_mode & 0o077 == 0


def test_local_report_crud_and_validation(tmp_path):
    database = Database(tmp_path / "reports.db")
    report = database.add_report(12.5, 78.25, 250, "potholes", "rough patch")

    assert database.list_reports() == [report]
    assert database.delete_report(report.report_id)
    assert database.list_reports() == []
    assert not database.delete_report(report.report_id)

    with pytest.raises(ValueError):
        database.add_report(91, 0, 100, "potholes")
    with pytest.raises(ValueError):
        database.add_report(0, 0, 100, "unknown")