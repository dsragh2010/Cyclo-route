from cycloroute import app_paths


def test_xdg_directories_follow_environment(tmp_path):
    home = tmp_path / "home"
    environ = {
        "XDG_DATA_HOME": str(tmp_path / "data"),
        "XDG_STATE_HOME": str(tmp_path / "state"),
        "XDG_CACHE_HOME": str(tmp_path / "cache"),
    }

    assert app_paths.user_data_dir(platform="linux", home=home, environ=environ) == tmp_path / "data" / "cycloroute"
    assert app_paths.user_state_dir(platform="linux", home=home, environ=environ) == tmp_path / "state" / "cycloroute"
    assert app_paths.user_cache_dir(platform="linux", home=home, environ=environ) == tmp_path / "cache" / "cycloroute"


def test_relative_xdg_directories_use_standard_defaults(tmp_path):
    home = tmp_path / "home"
    environ = {
        "XDG_DATA_HOME": "relative-data",
        "XDG_STATE_HOME": "relative-state",
        "XDG_CACHE_HOME": "relative-cache",
    }

    assert app_paths.user_data_dir(platform="linux", home=home, environ=environ) == home / ".local/share/cycloroute"
    assert app_paths.user_state_dir(platform="linux", home=home, environ=environ) == home / ".local/state/cycloroute"
    assert app_paths.user_cache_dir(platform="linux", home=home, environ=environ) == home / ".cache/cycloroute"


def test_windows_directories_use_appdata(tmp_path):
    environ = {"APPDATA": str(tmp_path / "roaming"), "LOCALAPPDATA": str(tmp_path / "local")}

    assert app_paths.user_data_dir(platform="win32", home=tmp_path, environ=environ) == (
        tmp_path / "roaming/CycloRoute"
    )
    assert app_paths.user_state_dir(platform="win32", home=tmp_path, environ=environ) == (
        tmp_path / "local/CycloRoute/Logs"
    )
    assert app_paths.user_cache_dir(platform="win32", home=tmp_path, environ=environ) == (
        tmp_path / "local/CycloRoute/Cache"
    )


def test_macos_directories_use_application_support_locations(tmp_path):
    home = tmp_path / "home"

    assert app_paths.user_data_dir(platform="darwin", home=home, environ={}) == (
        home / "Library/Application Support/CycloRoute"
    )
    assert app_paths.user_state_dir(platform="darwin", home=home, environ={}) == home / "Library/Logs/CycloRoute"
    assert app_paths.user_cache_dir(platform="darwin", home=home, environ={}) == home / "Library/Caches/CycloRoute"


def test_legacy_data_is_copied_once_to_user_directories(tmp_path, monkeypatch):
    legacy_root = tmp_path / "legacy-project"
    old_data = legacy_root / "data"
    old_data.mkdir(parents=True)
    (old_data / "cycloroute.db").write_text("old database")
    (old_data / "route_cache.json").write_text("old cache")

    data_dir = tmp_path / "new-data"
    cache_dir = tmp_path / "new-cache"
    monkeypatch.setattr(app_paths, "user_data_dir", lambda: data_dir)
    monkeypatch.setattr(app_paths, "user_cache_dir", lambda: cache_dir)

    app_paths.migrate_legacy_data(legacy_root)
    (data_dir / "cycloroute.db").write_text("new database")
    app_paths.migrate_legacy_data(legacy_root)

    assert (data_dir / "cycloroute.db").read_text() == "new database"
    assert (cache_dir / "route_cache.json").read_text() == "old cache"
    assert (old_data / "cycloroute.db").read_text() == "old database"


def test_legacy_migration_defaults_to_checkout_root(tmp_path, monkeypatch):
    checkout_root = tmp_path / "checkout"
    package_file = checkout_root / "src/cycloroute/app_paths.py"
    old_data = checkout_root / "data"
    old_data.mkdir(parents=True)
    package_file.parent.mkdir(parents=True, exist_ok=True)
    (old_data / "cycloroute.db").write_text("old database")
    monkeypatch.setattr(app_paths, "__file__", str(package_file))
    monkeypatch.setattr(app_paths, "user_data_dir", lambda: tmp_path / "new-data")
    monkeypatch.setattr(app_paths, "user_cache_dir", lambda: tmp_path / "new-cache")

    app_paths.migrate_legacy_data()

    assert (tmp_path / "new-data/cycloroute.db").read_text() == "old database"
