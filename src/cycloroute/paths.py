import os
import shutil
import sys
from pathlib import Path

from cycloroute.security import UnsafePathError, ensure_private_dir, secure_file


class AppPaths:
    def __init__(self, data_dir, cache_dir, state_dir):
        self.data_dir = data_dir
        self.cache_dir = cache_dir
        self.state_dir = state_dir

    @property
    def database(self):
        return self.data_dir / "cycloroute.db"

    @property
    def route_cache(self):
        return self.cache_dir / "route_cache.json"

    @property
    def log_file(self):
        return self.state_dir / "cycloroute.log"


def _xdg(name, fallback):
    value = os.environ.get(name)
    candidate = Path(value).expanduser() if value else fallback
    if candidate.is_absolute():
        return candidate
    return fallback


def _base_paths():
    home = Path.home()
    if sys.platform == "darwin":
        base = home / "Library"
        return base / "Application Support" / "CycloRoute", base / "Caches" / "CycloRoute", base / "Logs" / "CycloRoute"
    if os.name == "nt":
        roaming = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming")) / "CycloRoute"
        local = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local")) / "CycloRoute"
        return roaming, local / "Cache", local / "Logs"
    return (
        _xdg("XDG_DATA_HOME", home / ".local" / "share") / "cycloroute",
        _xdg("XDG_CACHE_HOME", home / ".cache") / "cycloroute",
        _xdg("XDG_STATE_HOME", home / ".local" / "state") / "cycloroute",
    )


def _copy_legacy(source, target):
    if not source.exists() and not source.is_symlink():
        return
    try:
        secure_file(source)
        if target.exists() or target.is_symlink():
            secure_file(target)
            return
        secure_file(target, create=True)
        shutil.copyfile(source, target)
        secure_file(target)
    except (OSError, UnsafePathError):
        return


def get_paths(legacy_dir=None):
    data_dir, cache_dir, state_dir = _base_paths()
    all_directories = [data_dir, cache_dir, state_dir]
    for path in all_directories:
        ensure_private_dir(path)
    paths = AppPaths(data_dir, cache_dir, state_dir)
    if legacy_dir is None:
        legacy_dir = Path(__file__).resolve().parents[2] / "data"
    _copy_legacy(Path(legacy_dir) / "cycloroute.db", paths.database)
    _copy_legacy(Path(legacy_dir) / "route_cache.json", paths.route_cache)
    return paths