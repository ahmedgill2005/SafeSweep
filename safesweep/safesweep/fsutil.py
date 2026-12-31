"""Small file-system helpers used by the scanner and the executor."""

import hashlib
import os
import shutil
import stat
import sys
from pathlib import Path

WINDOWS_JUNCTION = 0xA0000003


def is_link(path):
    try:
        info = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISLNK(info.st_mode) or getattr(info, "st_reparse_tag", 0) == WINDOWS_JUNCTION


def walk_files(root):
    """Yield every file and link under root without following links."""
    root = Path(root)
    if is_link(root) or root.is_file():
        yield root
        return
    stack = [root]
    while stack:
        current = stack.pop()
        for entry in sorted(os.scandir(current), key=lambda e: e.name):
            path = Path(entry.path)
            if is_link(path):
                yield path
            elif entry.is_dir(follow_symlinks=False):
                stack.append(path)
            else:
                yield path


def rel(path, root):
    return Path(path).relative_to(root).as_posix()


def file_hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def content_hash(root):
    """Hash names and contents of a file or directory tree."""
    root = Path(root)
    lines = []
    for path in walk_files(root):
        name = "." if path == root else rel(path, root)
        value = "link:" + os.readlink(path) if is_link(path) else file_hash(path)
        lines.append(f"{name}\0{value}")
    return hashlib.sha256("\n".join(sorted(lines)).encode("utf-8", "surrogatepass")).hexdigest()


def delete_tree(path):
    def make_writable(func, target, _):
        os.chmod(target, stat.S_IWRITE)
        func(target)

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=make_writable)
    else:
        shutil.rmtree(path, onerror=make_writable)


def human_size(num):
    for unit in ("B", "KB", "MB", "GB"):
        if abs(num) < 1024 or unit == "GB":
            return f"{num:.0f} {unit}" if unit == "B" else f"{num:.1f} {unit}"
        num /= 1024
