"""Simpler methods that SafeSweep is compared with."""

import os
from pathlib import Path

from safesweep.fsutil import is_link, rel
from safesweep.knowledge import DIR_NAMES
from safesweep.scanner import COPY_NAME


def name_cleaner(root):
    """Remove anything with a well-known artifact name, like many cleanup scripts do."""
    root, found = Path(root), []
    for folder, dirs, files in os.walk(root):
        for name in list(dirs):
            path = Path(folder) / name
            if name in (".git", ".safesweep") or is_link(path):
                dirs.remove(name)
            elif name in DIR_NAMES:
                found.append(rel(path, root))
                dirs.remove(name)
        for name in files:
            path = Path(folder) / name
            if path.suffix == ".log" or COPY_NAME.search(path.stem):
                found.append(rel(path, root))
    return found


def logic_only(scan):
    return [c.path for c in scan.candidates if c.status == "ELIGIBLE"]


def bayes_only(scan, limit=0.85):
    return [c.path for c in scan.candidates if c.confidence >= limit]
