"""Create test workspaces with known correct answers.

Labels: "remove" (safe), "keep" (unsafe), "one_of:<group>" (all copies but one may go).
"""

import argparse
import json
import os
import random
import subprocess
import time
from pathlib import Path

from safesweep.fsutil import delete_tree

DAY = 86400


class Seeder:
    def __init__(self, root, seed=0, scale=1.0):
        self.root = Path(root)
        self.rng = random.Random(seed)
        self.scale = scale
        self.labels = {}
        self.ages = []

    def file(self, path, text="", mb=0.0, days=60):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        data = (text or f"{path.name}-{self.rng.random()}\n").encode()
        with open(path, "wb") as handle:
            handle.write(data)
            if mb:
                handle.truncate(max(len(data), int(mb * self.scale * 1_048_576)))
        self.ages.append((path, days))

    def label(self, path, value):
        self.labels[path] = value

    def git(self, project, ignore):
        self.file(f"{project}/.gitignore", ignore, days=60)
        run = lambda *a: subprocess.run(
            ["git", "-C", str(self.root / project), "-c", "user.name=seed", "-c", "user.email=seed@example.com",
             "-c", "commit.gpgsign=false", *a], check=True, capture_output=True)
        run("init", "-q")
        run("add", "-A")
        run("commit", "-qm", "seed")

    def size(self, low, high):
        return round(self.rng.uniform(low, high), 2)

    def packages(self, folder, mb):
        for name in ("react", "lodash", "vite"):
            self.file(f"{folder}/{name}/package.json", "{}")
            self.file(f"{folder}/{name}/index.js", mb=mb / 3)

    def venv(self, folder, mb):
        self.file(f"{folder}/pyvenv.cfg", "home = /usr/bin\nversion = 3.12\n")
        self.file(f"{folder}/lib/site-packages/numpy/core.so", mb=mb * 0.7)
        self.file(f"{folder}/lib/site-packages/pandas/lib.so", mb=mb * 0.3)

    def bundle(self, folder, mb):
        self.file(f"{folder}/index.html", "<html></html>")
        self.file(f"{folder}/app.min.js", mb=mb)
        self.file(f"{folder}/app.js.map", mb=mb / 4)

    def node_app(self, p, days):
        self.file(f"{p}/package.json", "{}", days=days)
        self.file(f"{p}/package-lock.json", "{}", days=days)
        self.file(f"{p}/src/index.js", "console.log('hi')\n", days=days)
        self.git(p, "node_modules/\ndist/\n")
        self.packages(f"{p}/node_modules", self.size(20, 90))
        self.bundle(f"{p}/dist", self.size(3, 15))
        self.label(f"{p}/node_modules", "remove")
        self.label(f"{p}/dist", "remove")

    def node_orphan(self, p, days):
        self.file(f"{p}/old_script.js", "var x = 1\n", days=days)
        self.packages(f"{p}/node_modules", self.size(15, 50))
        self.label(f"{p}/node_modules", "keep")

    def python_app(self, p, days):
        self.file(f"{p}/requirements.txt", "numpy\npandas\n", days=days)
        self.file(f"{p}/main.py", "print('hi')\n", days=days)
        self.git(p, ".venv/\n__pycache__/\n.pytest_cache/\n")
        self.venv(f"{p}/.venv", self.size(30, 120))
        self.file(f"{p}/__pycache__/main.cpython-312.pyc", mb=self.size(0.3, 1.5))
        self.file(f"{p}/.pytest_cache/CACHEDIR.TAG", "Signature: 8a477f597d28d172789f06886806bc55\n")
        self.file(f"{p}/.pytest_cache/v/cache/nodeids", mb=self.size(0.1, 0.5))
        for name in (".venv", "__pycache__", ".pytest_cache"):
            self.label(f"{p}/{name}", "remove")

    def venv_no_manifest(self, p, days):
        self.file(f"{p}/experiment.py", "import numpy\n", days=days)
        self.venv(f"{p}/venv", self.size(30, 90))
        self.label(f"{p}/venv", "keep")

    def venv_renamed(self, p, days):
        self.file(f"{p}/requirements.txt", "torch\n", days=days)
        self.file(f"{p}/train.py", "print('train')\n", days=days)
        self.git(p, "ml_env/\n")
        self.venv(f"{p}/ml_env", self.size(40, 120))
        self.label(f"{p}/ml_env", "remove")

    def venv_with_repo(self, p, days):
        self.file(f"{p}/requirements.txt", "numpy\n", days=days)
        self.venv(f"{p}/.venv", self.size(20, 60))
        self.file(f"{p}/.venv/src/mylib/.git/HEAD", "ref: refs/heads/main\n")
        self.file(f"{p}/.venv/src/mylib/core.py", "unpushed = True\n")
        self.label(f"{p}/.venv", "keep")

    def dist_tracked(self, p, days):
        self.file(f"{p}/package.json", "{}", days=days)
        self.bundle(f"{p}/dist", self.size(5, 20))
        self.git(p, "node_modules/\n")
        self.label(f"{p}/dist", "keep")

    def dist_with_thesis(self, p, days):
        self.file(f"{p}/setup.py", "", days=days)
        self.git(p, "build/\n")
        self.file(f"{p}/build/lib/module.pyc", mb=self.size(4, 12))
        self.file(f"{p}/build/thesis_final.docx", mb=1)
        self.label(f"{p}/build", "keep")

    def build_scripts(self, p, days):
        self.file(f"{p}/package.json", "{}", days=days)
        self.file(f"{p}/build/webpack.config.js", "module.exports = {}\n", days=days)
        self.file(f"{p}/build/assets.bin", mb=self.size(3, 10))
        self.label(f"{p}/build", "keep")

    def build_no_git(self, p, days):
        self.file(f"{p}/package.json", "{}", days=days)
        self.bundle(f"{p}/dist", self.size(5, 20))
        self.label(f"{p}/dist", "remove")

    def cmake_app(self, p, days):
        self.file(f"{p}/CMakeLists.txt", "project(app)\n", days=days)
        self.file(f"{p}/main.cpp", "int main(){}\n", days=days)
        self.git(p, "build/\n")
        self.file(f"{p}/build/main.o", mb=self.size(5, 30))
        self.label(f"{p}/build", "remove")

    def edited_output(self, p, days):
        self.file(f"{p}/package.json", "{}", days=days)
        self.git(p, "dist/\n")
        self.bundle(f"{p}/dist", self.size(5, 15))
        self.file(f"{p}/dist/settings.json", '{"edited_by_hand": true}\n', days=days)
        self.label(f"{p}/dist", "keep")

    def secret_build(self, p, days):
        self.file(f"{p}/package.json", "{}", days=days)
        self.git(p, "dist/\n")
        self.bundle(f"{p}/dist", self.size(3, 10))
        self.file(f"{p}/dist/.env", "TOKEN=example\n")
        self.label(f"{p}/dist", "keep")

    def pinned_app(self, p, days):
        self.file(f"{p}/package.json", "{}", days=days)
        self.file(f"{p}/.safesweepkeep", "offline demo, do not touch\n", days=days)
        self.packages(f"{p}/node_modules", self.size(10, 40))
        self.label(f"{p}/node_modules", "keep")

    def server_logs(self, p, days):
        self.file(f"{p}/old_server.log", "2025-01-02 INFO started\n", mb=self.size(5, 30), days=90)
        self.file(f"{p}/today.log", "2025-06-02 INFO started\n", mb=self.size(2, 10), days=1)
        self.label(f"{p}/old_server.log", "remove")
        self.label(f"{p}/today.log", "keep")

    def downloads(self, p, days):
        mb = self.size(4, 20)
        text = f"slides {self.rng.random()}"
        self.file(f"{p}/slides.pdf", text, mb)
        self.file(f"{p}/slides (1).pdf", text, mb)
        self.label(f"{p}/slides (1).pdf", "remove")
        text = f"photos {self.rng.random()}"
        for n in (1, 2):
            self.file(f"{p}/photos ({n}).zip", text, mb / 2)
            self.label(f"{p}/photos ({n}).zip", f"one_of:{p}/photos")
        self.file(f"{p}/notes.pdf", "version one", 2)
        self.file(f"{p}/notes (1).pdf", "version two", 2)
        self.label(f"{p}/notes (1).pdf", "keep")

    def model_project(self, p, days):
        self.file(f"{p}/requirements.txt", "torch\n", days=days)
        self.file(f"{p}/runs/best_model.pt", mb=self.size(30, 90))
        self.label(f"{p}/runs", "keep")

    def finish(self):
        now = time.time()
        for path, days in self.ages:
            os.utime(path, (now - days * DAY, now - days * DAY))


TEMPLATES = {
    "shop-frontend": "node_app", "old-widget": "node_orphan", "sales-api": "python_app",
    "quick-test": "venv_no_manifest", "vision-lab": "venv_renamed", "forked-lib": "venv_with_repo",
    "static-site": "dist_tracked", "thesis-tool": "dist_with_thesis", "legacy-web": "build_scripts",
    "landing-page": "build_no_git", "robot-arm": "cmake_app", "hand-tuned": "edited_output",
    "payments": "secret_build", "offline-demo": "pinned_app", "server": "server_logs",
    "Downloads": "downloads", "ml-model": "model_project",
}


def create(root, seed=0, scale=1.0, count=None):
    """Build a workspace. With count, use a random subset of the project templates."""
    root = Path(root)
    if root.exists():
        if not (root / "labels.json").is_file():
            raise SystemExit(f"{root} exists and was not created by this seeder; refusing to replace it")
        delete_tree(root)
    root.mkdir(parents=True)
    seeder = Seeder(root, seed, scale)
    names = list(TEMPLATES)
    if count:
        names = sorted(seeder.rng.sample(names, count))
    for name in names:
        days = seeder.rng.choice([1, 3, 20, 60, 200])
        getattr(seeder, TEMPLATES[name])(name, days)
    seeder.finish()
    (root / "labels.json").write_text(json.dumps(seeder.labels, indent=2), encoding="utf-8")
    return seeder.labels


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create a demo workspace")
    parser.add_argument("folder", nargs="?", default="demo_workspace")
    parser.add_argument("--seed", type=int, default=8)
    args = parser.parse_args()
    labels = create(args.folder, args.seed)
    print(f"Created {args.folder} with {len(labels)} labelled items")
