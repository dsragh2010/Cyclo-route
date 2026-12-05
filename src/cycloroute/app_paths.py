"""Resolve user-specific locations for CycloRoute files."""

import os
import shutil
import sys
from pathlib import Path

from . import private_files

APP_NAME = "cycloroute"
WINDOWS_APP_NAME = "CycloRoute"


def _environment(environ):
    return os.environ if environ is None else environ


def _home(home):
    return Path.home() if home is None else Path(home)


def _configured_dir(environ, name, fallback):
    value = environ.get(name)
    if value:
        path = Path(value)
        if path.is_absolute():
            return path
    return fallback


def user_data_dir(*, platform=None, home=None, environ=None):
    platform = sys.platform if platform is None else platform
    environ = _environment(environ)
    home = _home(home)

    if platform == "win32":
        base = _configured_dir(environ, "APPDATA", home / "AppData/Roaming")
        return base / WINDOWS_APP_NAME
    if platform == "darwin":
        return home / "Library/Application Support" / WINDOWS_APP_NAME

    base = _configured_dir(environ, "XDG_DATA_HOME", home / ".local/share")
    return base / APP_NAME


def user_state_dir(*, platform=None, home=None, environ=None):
    platform = sys.platform if platform is None else platform
    environ = _environment(environ)
    home = _home(home)

    if platform == "win32":
        base = _configured_dir(environ, "LOCALAPPDATA", home / "AppData/Local")
        return base / WINDOWS_APP_NAME / "Logs"
    if platform == "darwin":
        return home / "Library/Logs" / WINDOWS_APP_NAME

    base = _configured_dir(environ, "XDG_STATE_HOME", home / ".local/state")
    return base / APP_NAME


def user_cache_dir(*, platform=None, home=None, environ=None):
    platform = sys.platform if platform is None else platform
    environ = _environment(environ)
    home = _home(home)

    if platform == "win32":
        base = _configured_dir(environ, "LOCALAPPDATA", home / "AppData/Local")
        return base / WINDOWS_APP_NAME / "Cache"
    if platform == "darwin":
        return home / "Library/Caches" / WINDOWS_APP_NAME

    base = _configured_dir(environ, "XDG_CACHE_HOME", home / ".cache")
    return base / APP_NAME


def migrate_legacy_data(legacy_root=None):
    """Copy persistent files from the old checkout layout when needed."""
    legacy_root = Path(__file__).resolve().parents[2] if legacy_root is None else Path(legacy_root)
    legacy_data_dir = legacy_root / "data"
    files = (
        (legacy_data_dir / "cycloroute.db", user_data_dir() / "cycloroute.db"),
        (legacy_data_dir / "route_cache.json", user_cache_dir() / "route_cache.json"),
    )
    for source, destination in files:
        if not private_files.validate_owned_regular_file(source):
            continue
        if not private_files.ensure_private_file(destination, create=False):
            continue
        try:
            destination.lstat()
        except FileNotFoundError:
            if not private_files.ensure_private_file(destination):
                continue
            try:
                shutil.copyfile(source, destination)
            except OSError:
                destination.unlink(missing_ok=True)
                raise
