import os
import stat

import pytest

from cycloroute import analysis, app_paths, database, private_files


@pytest.mark.skipif(os.name == "nt", reason="Windows does not support POSIX permission modes")
def test_database_and_journal_are_private_with_permissive_umask(tmp_path, monkeypatch):
    database_path = tmp_path / "data" / "cycloroute.db"
    monkeypatch.setattr(database, "DATA_DIR", database_path.parent)
    monkeypatch.setattr(database, "DB_PATH", database_path)
    previous_umask = os.umask(0o022)
    try:
        connection = database.get_connection()
        try:
            connection.execute("CREATE TABLE private_data (value TEXT)")
            connection.execute("INSERT INTO private_data VALUES ('route details')")
            journal_path = database_path.with_name(database_path.name + "-journal")
            assert stat.S_IMODE(database_path.stat().st_mode) == 0o600
            assert stat.S_IMODE(journal_path.stat().st_mode) == 0o600
        finally:
            connection.rollback()
            connection.close()
    finally:
        os.umask(previous_umask)


@pytest.mark.skipif(os.name == "nt", reason="Windows does not support POSIX permission modes")
def test_route_cache_is_private_with_permissive_umask(tmp_path, monkeypatch):
    cache_base = tmp_path / "xdg-cache"
    cache_path = cache_base / "cycloroute" / "route_cache.json"
    monkeypatch.setattr(analysis, "CACHE_PATH", cache_path)
    previous_umask = os.umask(0o022)
    try:
        analysis._save_cache({"route": {"points": [[0.0, 0.0]]}})
    finally:
        os.umask(previous_umask)

    assert stat.S_IMODE(cache_base.stat().st_mode) == 0o700
    assert stat.S_IMODE(cache_path.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE(cache_path.stat().st_mode) == 0o600
    assert list(cache_path.parent.iterdir()) == [cache_path]


@pytest.mark.skipif(os.name == "nt", reason="Windows does not support POSIX permission modes")
def test_existing_directory_and_file_are_tightened(tmp_path):
    directory = tmp_path / "old-data"
    directory.mkdir(mode=0o755)
    file_path = directory / "report.txt"
    file_path.write_text("private report")
    os.chmod(directory, 0o755)
    os.chmod(file_path, 0o644)

    assert private_files.ensure_private_directory(directory)
    assert private_files.ensure_private_file(file_path)

    assert stat.S_IMODE(directory.stat().st_mode) == 0o700
    assert stat.S_IMODE(file_path.stat().st_mode) == 0o600


@pytest.mark.skipif(os.name == "nt", reason="Symlink permissions are POSIX-specific")
def test_symlink_is_refused_without_chmodding_target(tmp_path):
    target = tmp_path / "target.txt"
    target.write_text("do not change")
    os.chmod(target, 0o644)
    link = tmp_path / "link.txt"
    link.symlink_to(target)

    assert not private_files.ensure_private_file(link)
    assert stat.S_IMODE(target.stat().st_mode) == 0o644


@pytest.mark.skipif(os.name == "nt", reason="Windows does not support POSIX permission modes")
def test_foreign_owned_file_is_refused_without_chmod(monkeypatch, tmp_path):
    target = tmp_path / "foreign.txt"
    target.write_text("leave permissions alone")
    os.chmod(target, 0o644)
    monkeypatch.setattr(private_files, "_is_owned_by_current_user", lambda metadata: False)

    assert not private_files.ensure_private_file(target, secure_parent=False)
    assert stat.S_IMODE(target.stat().st_mode) == 0o644


@pytest.mark.skipif(os.name == "nt", reason="Windows does not support POSIX permission modes")
def test_legacy_migration_creates_private_copies(tmp_path, monkeypatch):
    legacy_data = tmp_path / "legacy" / "data"
    legacy_data.mkdir(parents=True)
    (legacy_data / "cycloroute.db").write_text("database")
    (legacy_data / "route_cache.json").write_text("{}")
    data_dir = tmp_path / "xdg-data" / "cycloroute"
    cache_dir = tmp_path / "xdg-cache" / "cycloroute"
    monkeypatch.setattr(app_paths, "user_data_dir", lambda: data_dir)
    monkeypatch.setattr(app_paths, "user_cache_dir", lambda: cache_dir)
    previous_umask = os.umask(0o022)
    try:
        app_paths.migrate_legacy_data(tmp_path / "legacy")
    finally:
        os.umask(previous_umask)

    for path in (data_dir / "cycloroute.db", cache_dir / "route_cache.json"):
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE(data_dir.stat().st_mode) == 0o700
    assert stat.S_IMODE(cache_dir.stat().st_mode) == 0o700


@pytest.mark.skipif(os.name == "nt", reason="Windows does not support POSIX permission modes")
def test_database_wal_sidecars_are_private(tmp_path, monkeypatch):
    database_path = tmp_path / "data" / "cycloroute.db"
    monkeypatch.setattr(database, "DATA_DIR", database_path.parent)
    monkeypatch.setattr(database, "DB_PATH", database_path)
    previous_umask = os.umask(0o022)
    try:
        connection = database.get_connection()
        try:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("CREATE TABLE private_data (value TEXT)")
            connection.execute("INSERT INTO private_data VALUES ('route details')")
            for suffix in ("-wal", "-shm"):
                sidecar = database_path.with_name(database_path.name + suffix)
                assert stat.S_IMODE(sidecar.stat().st_mode) == 0o600
        finally:
            connection.rollback()
            connection.close()
    finally:
        os.umask(previous_umask)


@pytest.mark.skipif(os.name == "nt", reason="Windows does not support POSIX permission modes")
@pytest.mark.usefixtures("temp_db")
def test_exported_csv_is_private(tmp_path):
    target = tmp_path / "logs.csv"
    previous_umask = os.umask(0o022)
    try:
        database.export_logs_csv(target)
    finally:
        os.umask(previous_umask)

    assert stat.S_IMODE(target.stat().st_mode) == 0o600
