"""Shared pytest setup. Having this file in the project root also puts the root on sys.path,
so tests can simply `import physics`, `import database`, and so on."""

import pytest

import analysis
import database


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    """A fresh empty database (and route cache) in a temporary folder, so tests never touch real data."""
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(analysis, "CACHE_PATH", tmp_path / "route_cache.json")
    database.create_tables()
    return tmp_path / "test.db"
