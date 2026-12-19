import os

import pytest

from cycloroute import paths, security


def test_absolute_xdg_paths_and_owner_only_modes(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg-data"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "xdg-cache"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "xdg-state"))

    app_paths = paths.get_paths(legacy_dir=tmp_path / "no-legacy")

    assert app_paths.data_dir == tmp_path / "xdg-data" / "cycloroute"
    if os.name == "posix":
        for directory in (app_paths.data_dir, app_paths.cache_dir, app_paths.state_dir):
            assert directory.stat().st_mode & 0o777 == 0o700


def test_legacy_copy_does_not_replace_current_data(monkeypatch, tmp_path):
    data_base, cache_base, state_base = (tmp_path / name for name in ("data", "cache", "state"))
    monkeypatch.setenv("XDG_DATA_HOME", str(data_base))
    monkeypatch.setenv("XDG_CACHE_HOME", str(cache_base))
    monkeypatch.setenv("XDG_STATE_HOME", str(state_base))
    legacy = tmp_path / "old-checkout"
    legacy.mkdir()
    (legacy / "cycloroute.db").write_bytes(b"old")

    first_paths = paths.get_paths(legacy)
    assert first_paths.database.read_bytes() == b"old"
    first_paths.database.write_bytes(b"new")
    paths.get_paths(legacy)
    assert first_paths.database.read_bytes() == b"new"


def test_security_refuses_symlinks_and_foreign_owners(monkeypatch, tmp_path):
    real_dir = tmp_path / "real"
    real_dir.mkdir()
    link = tmp_path / "linked"
    link.symlink_to(real_dir, target_is_directory=True)
    with pytest.raises(security.UnsafePathError):
        security.ensure_private_dir(link)

    nested_link = tmp_path / "nested-link"
    nested_link.symlink_to(real_dir, target_is_directory=True)
    with pytest.raises(security.UnsafePathError):
        security.ensure_private_dir(nested_link / "managed")

    target = tmp_path / "file.txt"
    target.write_text("private")
    file_link = tmp_path / "file-link"
    file_link.symlink_to(target)
    with pytest.raises(security.UnsafePathError):
        security.secure_file(file_link)

    if os.name == "posix":
        monkeypatch.setattr(security.os, "getuid", lambda: target.stat().st_uid + 1)
        with pytest.raises(security.UnsafePathError):
            security.secure_file(target)