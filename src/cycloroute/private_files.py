"""Helpers for keeping local application files private."""

import logging
import os
import stat
import tempfile
from pathlib import Path

log = logging.getLogger(__name__)


def _is_owned_by_current_user(metadata):
    return os.name == "nt" or metadata.st_uid == os.geteuid()


def _create_missing_directories(path):
    missing = []
    current = path
    while True:
        try:
            metadata = current.lstat()
        except FileNotFoundError:
            if current.parent == current:
                raise
            missing.append(current)
            current = current.parent
            continue

        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise OSError(f"{current} is not a real directory")
        break

    for directory in reversed(missing):
        try:
            directory.mkdir(mode=0o700)
        except FileExistsError:
            pass
        metadata = directory.lstat()
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            raise OSError(f"{directory} is not a real directory")


def ensure_private_directory(path):
    """Create the directory if needed and set owner-only permissions on POSIX."""
    path = Path(path)
    try:
        _create_missing_directories(path)
        metadata = path.lstat()
        if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISDIR(metadata.st_mode):
            log.warning("Refusing to use %s: it is not a real directory", path)
            return False
        if not _is_owned_by_current_user(metadata):
            log.warning("Refusing to use %s: it is not owned by the current user", path)
            return False
        if os.name != "nt":
            os.chmod(path, 0o700, follow_symlinks=False)
    except OSError as exc:
        log.warning("Could not secure directory %s: %s", path, exc)
        return False
    return True


def _validate_regular_file(path):
    try:
        metadata = path.lstat()
    except FileNotFoundError:
        return None
    if stat.S_ISLNK(metadata.st_mode) or not stat.S_ISREG(metadata.st_mode):
        log.warning("Refusing to use %s: it is not a regular file", path)
        return False
    if not _is_owned_by_current_user(metadata):
        log.warning("Refusing to use %s: it is not owned by the current user", path)
        return False
    return metadata


def _prepare_file_parent(path, secure_parent):
    if secure_parent:
        return ensure_private_directory(path.parent)
    try:
        parent = path.parent.lstat()
    except OSError as exc:
        log.warning("Could not access directory %s for %s: %s", path.parent, path, exc)
        return False
    if stat.S_ISLNK(parent.st_mode) or not stat.S_ISDIR(parent.st_mode):
        log.warning("Refusing to use %s: its parent is not a real directory", path)
        return False
    return True


def _create_file(path):
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(path, flags, 0o600)
    except FileExistsError:
        return
    os.close(descriptor)


def validate_owned_regular_file(path):
    """Check that this is a regular file owned by the current user on POSIX."""
    path = Path(path)
    metadata = _validate_regular_file(path)
    return metadata is not None and metadata is not False


def ensure_private_file(path, *, create=True, secure_parent=True):
    """Create the file if needed and set owner-only permissions on POSIX."""
    path = Path(path)
    if not _prepare_file_parent(path, secure_parent):
        return False

    try:
        metadata = _validate_regular_file(path)
        if metadata is None:
            if not create:
                return True
            _create_file(path)
            metadata = _validate_regular_file(path)
        if metadata is False or metadata is None:
            return False
        if os.name != "nt":
            os.chmod(path, 0o600, follow_symlinks=False)
    except OSError as exc:
        log.warning("Could not secure file %s: %s", path, exc)
        return False
    return True


def create_private_temp_file(directory, *, prefix):
    """Create a temporary file with owner-only permissions on POSIX."""
    directory = Path(directory)
    if not ensure_private_directory(directory):
        raise PermissionError(f"Refusing to create a temporary file in {directory}")
    descriptor, name = tempfile.mkstemp(prefix=prefix, dir=directory)
    if os.name != "nt":
        os.fchmod(descriptor, 0o600)
    return descriptor, Path(name)
