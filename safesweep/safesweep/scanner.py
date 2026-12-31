"""Perception: walk the workspace and turn what is found into facts and evidence."""

import hashlib
import os
import re
import shutil
import subprocess
import time
from collections import defaultdict
from pathlib import Path

import psutil

from . import knowledge as kb
from .fsutil import file_hash, is_link, rel, walk_files
from .models import Candidate, ScanResult

COPY_NAME = re.compile(r"( \(\d+\)| - Copy( \(\d+\))?|_copy\d*)$", re.IGNORECASE)
LOG_LINE = re.compile(rb"^\W?(\d{4}-\d\d-\d\d|\d\d:\d\d:\d\d|DEBUG|INFO|WARN|ERROR)")


def path_id(path):
    return hashlib.sha1(path.encode("utf-8", "surrogatepass")).hexdigest()[:8]


class Scanner:
    def __init__(self, workspace):
        self.root = Path(workspace).resolve()
        self.now = time.time()
        self.candidates = []
        self.skipped = []
        self.logs = []
        self.by_size = defaultdict(list)
        self.source_mtime = defaultdict(float)
        self.total_bytes = 0
        self.total_files = 0

    def scan(self):
        started = time.perf_counter()
        self._walk(self.root, self.root)
        self._add_logs()
        groups = self._add_duplicates()
        self._add_git_facts()
        self._add_process_facts()
        for c in self.candidates:
            if self.now - self.source_mtime[c.project] < kb.ACTIVE_DAYS * 86400:
                c.facts.add("active_project")
        self.candidates.sort(key=lambda c: c.path)
        return ScanResult(
            workspace=str(self.root), candidates=self.candidates, skipped=self.skipped,
            dup_groups=groups, total_bytes=self.total_bytes, total_files=self.total_files,
            seconds=time.perf_counter() - started,
        )

    def _walk(self, folder, project):
        try:
            entries = sorted(os.scandir(folder), key=lambda e: e.name)
        except OSError as error:
            self.skipped.append((self._name(folder), f"cannot read folder: {error.strerror}"))
            return
        names = {e.name for e in entries}
        if names & kb.PROJECT_MARKERS:
            project = folder
        for entry in entries:
            path = Path(entry.path)
            if is_link(path):
                self.skipped.append((rel(path, self.root), "symbolic link, never followed"))
            elif entry.is_dir(follow_symlinks=False):
                if entry.name in (".git", kb.STATE_DIR):
                    continue
                kind = self._dir_kind(path)
                if kind:
                    self._add_directory(path, kind, project, names)
                else:
                    self._walk(path, project)
            else:
                self._see_file(path, project)

    def _name(self, path):
        return "." if Path(path) == self.root else rel(path, self.root)

    @staticmethod
    def _dir_kind(path):
        if path.name in kb.DIR_NAMES:
            return kb.DIR_NAMES[path.name]
        if (path / "pyvenv.cfg").is_file():
            return "venv"
        if (path / "CACHEDIR.TAG").is_file():
            return "tool_cache"
        return None

    def _see_file(self, path, project):
        try:
            info = path.stat()
        except OSError:
            return
        self.total_bytes += info.st_size
        self.total_files += 1
        if path.suffix.lower() == ".log":
            if info.st_size >= kb.LOG_MIN_BYTES:
                self.logs.append((path, project))
            return
        key = self._name(project)
        self.source_mtime[key] = max(self.source_mtime[key], info.st_mtime)
        if info.st_size >= kb.DUPLICATE_MIN_BYTES:
            self.by_size[info.st_size].append((path, project))

    def _make(self, path, kind, project):
        c = Candidate(
            id=path_id(rel(path, self.root)), path=rel(path, self.root), kind=kind,
            project=self._name(project), size=0, files=0, newest=0.0, fingerprint="",
        )
        c.facts.add("kind:" + kb.KINDS[kind].group)
        lines, depth_base = [], len(path.parts)
        try:
            for item in walk_files(path):
                info = item.lstat()
                c.size += info.st_size
                c.files += 1
                c.newest = max(c.newest, info.st_mtime)
                lines.append(f"{item.relative_to(path)}|{info.st_size}|{info.st_mtime_ns}")
                if path.is_dir():
                    self._check_hazards(c, item, len(item.parts) - depth_base)
        except OSError:
            c.facts.add("scan_error")
        c.fingerprint = hashlib.sha256("\n".join(sorted(lines)).encode("utf-8", "surrogatepass")).hexdigest()
        self.total_bytes += c.size
        self.total_files += c.files
        self.candidates.append(c)
        return c

    @staticmethod
    def _check_hazards(c, item, depth):
        name, suffix = item.name, item.suffix.lower()
        shallow = depth == 1
        group = kb.KINDS[c.kind].group
        if ".git" in item.parts[-depth:]:
            c.facts.add("contains_repo")
        if name == kb.PIN_FILE:
            c.facts.add("pinned")
        if group != "dependency" or shallow:
            if name in kb.SECRET_NAMES or suffix in kb.SECRET_SUFFIXES:
                c.facts.add("has_secret")
        if group == "dependency" and shallow and suffix in kb.USER_SUFFIXES | kb.SOURCE_SUFFIXES:
            c.facts.add("has_user_content")
        if group in ("generated", "cache") and suffix in kb.USER_SUFFIXES:
            c.facts.add("has_user_content")
        if c.kind == "pycache" and suffix != ".pyc":
            c.facts.add("has_user_content")

    def _add_directory(self, path, kind, project, siblings):
        c = self._make(path, kind, project)
        generic = path.name in kb.GENERIC_NAMES
        c.evidence["specific_name"] = path.name in kb.DIR_NAMES and not generic
        if generic:
            c.facts.add("name_generic")
        if kind in kb.RECIPES:
            found = next(((m, r) for m, r in kb.RECIPES[kind] if m in siblings), None)
            c.evidence["marker_near"] = found is not None
            if found:
                c.facts.add("has_recipe")
                c.recipe = found[1].format(name=path.name)
        else:
            c.recipe = kb.AUTO_RECIPES[kind]
        c.evidence["signature_match"] = self._signature(path, kind)
        if (path.parent / kb.PIN_FILE).is_file():
            c.facts.add("pinned")

    @staticmethod
    def _signature(path, kind):
        try:
            if kind == "node_modules":
                return any((d / "package.json").is_file() for d in path.iterdir() if d.is_dir())
            if kind == "venv":
                return (path / "pyvenv.cfg").is_file()
            if kind == "tool_cache":
                return (path / "CACHEDIR.TAG").is_file()
            files = list(walk_files(path))
        except OSError:
            return False
        if kind == "pycache":
            return bool(files) and all(f.suffix == ".pyc" for f in files)
        return any(
            f.suffix.lower() in kb.BUILD_OUTPUT_SUFFIXES or f.name.endswith(kb.BUILD_OUTPUT_ENDINGS)
            for f in files
        )

    def _add_logs(self):
        for path, project in self.logs:
            self.total_bytes -= path.stat().st_size
            self.total_files -= 1
            c = self._make(path, "log", project)
            c.recipe = kb.AUTO_RECIPES["log"]
            c.evidence["specific_name"] = True
            with open(path, "rb") as handle:
                c.evidence["signature_match"] = bool(LOG_LINE.match(handle.read(64)))
            if self.now - c.newest < kb.LOG_STALE_DAYS * 86400:
                c.facts.add("recent_log")

    def _add_duplicates(self):
        groups = {}
        for same_size in self.by_size.values():
            if len(same_size) < 2:
                continue
            by_hash = defaultdict(list)
            for path, project in same_size:
                try:
                    by_hash[file_hash(path)].append((path, project))
                except OSError:
                    self.skipped.append((rel(path, self.root), "cannot read file"))
            for digest, members in by_hash.items():
                copies = [m for m in members if COPY_NAME.search(m[0].stem)]
                if len(members) < 2 or not copies:
                    continue
                group = digest[:12]
                groups[group] = sorted(rel(p, self.root) for p, _ in members)
                for path, project in copies:
                    self.total_bytes -= path.stat().st_size
                    self.total_files -= 1
                    c = self._make(path, "duplicate", project)
                    c.group = group
                    c.facts.add("copy_name")
                    c.recipe = kb.AUTO_RECIPES["duplicate"]
                    c.evidence.update(specific_name=True, signature_match=True)
        return groups

    def _repo_root(self, path):
        for parent in path.parents:
            if (parent / ".git").exists():
                return parent
        return None

    def _add_git_facts(self):
        repos = defaultdict(list)
        for c in self.candidates:
            repo = self._repo_root(self.root / c.path)
            if repo:
                c.facts.add("in_git_repo")
                repos[repo].append(c)
        for repo, items in repos.items():
            tracked = self._git(repo, ["ls-files", "-z"])
            names = {c.id: rel(self.root / c.path, repo) for c in items}
            ignored = self._git(repo, ["check-ignore", "-z", "--stdin"], "\0".join(names.values()), ok=(0, 1))
            if tracked is None or ignored is None:
                for c in items:
                    c.facts.add("git_error")
                continue
            tracked, ignored = tracked.split("\0"), set(ignored.split("\0"))
            above = repo != self.root and self.root.is_relative_to(repo)
            hidden = above and bool(self._git(repo, ["check-ignore", rel(self.root, repo)], ok=(0, 1)))
            for c in items:
                name = names[c.id]
                if hidden:
                    c.facts.discard("in_git_repo")
                if any(t == name or t.startswith(name + "/") for t in tracked):
                    c.facts.add("git_tracked")
                if hidden:
                    continue
                c.evidence["git_ignored"] = name in ignored
                if name in ignored:
                    c.facts.add("git_ignored")

    @staticmethod
    def _git(repo, args, stdin=None, ok=(0,)):
        if not shutil.which("git"):
            return None
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env["GIT_OPTIONAL_LOCKS"] = "0"
        try:
            done = subprocess.run(
                ["git", "-c", "core.fsmonitor=false", "-C", str(repo), *args],
                input=stdin.encode("utf-8", "surrogateescape") if stdin is not None else None,
                capture_output=True, timeout=30, env=env,
            )
        except (OSError, subprocess.TimeoutExpired):
            return None
        return done.stdout.decode("utf-8", "surrogateescape") if done.returncode in ok else None

    def _add_process_facts(self):
        used = set()
        for process in psutil.process_iter():
            try:
                with process.oneshot():
                    values = [process.cwd(), process.exe(), *process.cmdline()]
            except (psutil.Error, OSError):
                continue
            for value in values:
                if value and os.path.isabs(value):
                    path = Path(value)
                    if path.is_relative_to(self.root) and path != self.root:
                        used.add(path)
        for c in self.candidates:
            target = self.root / c.path
            project = self.root / c.project
            for path in used:
                if path.is_relative_to(target):
                    c.facts.add("in_use")
                elif project != self.root and path.is_relative_to(project):
                    c.facts.add("active_project")


def scan_workspace(workspace):
    return Scanner(workspace).scan()
