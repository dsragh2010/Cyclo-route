import os
import stat
from pathlib import Path


class UnsafePathError(OSError):
    pass


def _check_owner(path, info):
    if os.name == "posix" and info.st_uid != os.getuid():
        raise UnsafePathError(f"Refusing path not owned by the current user: {path}")


def _reject_symlink_components(path):
    absolute = Path(os.path.abspath(path))
    components = [absolute]
    for parent in absolute.parents:
        components.append(parent)
    for component in components:
        try:
            info = component.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(info.st_mode):
            raise UnsafePathError(f"Refusing path containing a symlink: {component}")


def ensure_private_dir(path):
    path = Path(path).expanduser()
    _reject_symlink_components(path)
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    _reject_symlink_components(path)
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISDIR(info.st_mode):
        raise UnsafePathError(f"Refusing non-directory or symlink: {path}")
    _check_owner(path, info)
    if os.name == "posix":
        path.chmod(0o700)
    return path


def secure_file(path, create=False):
    path = Path(path).expanduser()
    ensure_private_dir(path.parent)
    if not path.exists() and not path.is_symlink():
        if not create:
            return path
        flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        descriptor = os.open(path, flags, 0o600)
        os.close(descriptor)
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise UnsafePathError(f"Refusing non-regular file or symlink: {path}")
    _check_owner(path, info)
    if os.name == "posix":
        path.chmod(0o600)
    return path