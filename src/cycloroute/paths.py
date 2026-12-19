"""Per-user data locations and safe migration of legacy checkout data."""

from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from cycloroute.security import UnsafePathError, ensure_private_dir, secure_file


@dataclass(frozen=True)
class AppPaths:
    data_dir: Path
    cache_dir: Path
    state_dir: Path

    @property
    def database(self) -> Path:
        return self.data_dir / "cycloroute.db"

    @property
    def route_cache(self) -> Path:
        return self.cache_dir / "route_cache.json"

    @property
    def log_file(self) -> Path:
        return self.state_dir / "cycloroute.log"


def _xdg(name: str, fallback: Path) -> Path:
    value = os.environ.get(name)
    candidate = Path(value).expanduser() if value else fallback
    return candidate if candidate.is_absolute() else fallback


def _base_paths() -> tuple[Path, Path, Path]:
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


def _copy_legacy(source: Path, target: Path) -> None:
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


def get_paths(legacy_dir: Path | None = None) -> AppPaths:
    data_dir, cache_dir, state_dir = _base_paths()
    for path in (data_dir, cache_dir, state_dir):
        ensure_private_dir(path)
    paths = AppPaths(data_dir, cache_dir, state_dir)
    if legacy_dir is None:
        legacy_dir = Path(__file__).resolve().parents[2] / "data"
    _copy_legacy(Path(legacy_dir) / "cycloroute.db", paths.database)
    _copy_legacy(Path(legacy_dir) / "route_cache.json", paths.route_cache)
    return paths