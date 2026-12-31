"""Hard safety checks that run again right before a file operation."""

import os
import re
from pathlib import Path, PurePosixPath, PureWindowsPath

from .fsutil import is_link
from .knowledge import STATE_DIR


class SafetyError(Exception):
    """Raised when an action is refused."""


def check_workspace(path):
    root = Path(path).expanduser()
    if not root.is_dir():
        raise SafetyError(f"workspace does not exist: {path}")
    if is_link(root):
        raise SafetyError("workspace must be a real folder, not a link")
    root = root.resolve()
    home = Path.home().resolve()
    if root == Path(root.anchor) or root == home or home.is_relative_to(root):
        raise SafetyError("workspace is too broad: choose a project folder, not a drive or home folder")
    system = [os.environ.get(k) for k in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramData")]
    system += ["/bin", "/boot", "/dev", "/etc", "/lib", "/proc", "/sbin", "/sys", "/usr", "/System", "/Library"]
    for folder in filter(None, system):
        if Path(folder).exists() and root.is_relative_to(Path(folder).resolve()):
            raise SafetyError("workspace is inside a system folder")
    if {".git", STATE_DIR} & set(root.parts):
        raise SafetyError("workspace is inside a .git or .safesweep folder")
    return root


def resolve_inside(root, relative):
    """Return the absolute path of an item, or refuse it."""
    pure, windows = PurePosixPath(relative), PureWindowsPath(relative)
    if not relative or pure.is_absolute() or windows.is_absolute() or windows.drive:
        raise SafetyError("path must be relative to the workspace")
    if ".." in pure.parts or ".." in windows.parts or str(pure) == ".":
        raise SafetyError("path leaves the workspace")
    lowered = {part.lower() for part in windows.parts}
    if {".git", STATE_DIR} & lowered:
        raise SafetyError("path is inside a protected control folder")
    current = root
    for part in pure.parts:
        current = current / part
        if is_link(current):
            raise SafetyError("path goes through a symbolic link")
    if not current.parent.resolve().is_relative_to(root):
        raise SafetyError("path leaves the workspace")
    return current


def check_action_id(action_id):
    if not re.fullmatch(r"[0-9a-f]{12}", str(action_id)):
        raise SafetyError("invalid action id")
    return action_id
