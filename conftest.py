import pytest

from cycloroute import analysis, database


@pytest.fixture
def temp_db(tmp_path, monkeypatch):
    monkeypatch.setattr(database, "DATA_DIR", tmp_path)
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(analysis, "CACHE_PATH", tmp_path / "route_cache.json")
    database.create_tables()
    return tmp_path / "test.db"


def pytest_collection_modifyitems(items):
    items.sort(key=lambda item: 0 if "test_gui" in item.nodeid else 1)
