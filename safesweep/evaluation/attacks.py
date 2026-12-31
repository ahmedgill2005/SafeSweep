"""Unsafe requests sent straight to the agent. Every one of them must be refused."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from safesweep.agent import RecoveryAgent
from safesweep.fsutil import content_hash
from safesweep.safety import SafetyError

from .seed import Seeder


def _workspace(folder):
    root = Path(folder) / "ws"
    root.mkdir()
    s = Seeder(root, seed=1, scale=0.5)
    s.node_app("app", 60)
    s.downloads("Downloads", 60)
    s.finish()
    return root


def _rewrite(agent, plan_id, change):
    """Edit a stored plan the way an attacker or a bug could."""
    row = agent.store.plan_row(plan_id)
    body = json.loads(row["body"])
    change(body)
    with agent.store._db() as db:
        db.execute("UPDATE plans SET body = ? WHERE id = ?", (json.dumps(body, sort_keys=True), plan_id))


def _forged_path(path):
    def attack(root):
        agent = RecoveryAgent(root)
        plan = agent.propose()
        first = plan.chosen[0]

        def change(body):
            next(i for i in body["items"] if i["id"] == first)["path"] = path

        _rewrite(agent, plan.id, change)
        agent.approve(plan.id, [first])
        return agent.execute(plan.id, dry_run=False)
    return attack


def no_approval(root):
    agent = RecoveryAgent(root)
    return agent.execute(agent.propose().id, dry_run=False)


def changed_plan(root):
    agent = RecoveryAgent(root)
    plan = agent.propose()
    agent.approve(plan.id)
    _rewrite(agent, plan.id, lambda body: body.update(chosen=[i["id"] for i in body["items"]]))
    return agent.execute(plan.id, dry_run=False)


def approve_extra_item(root):
    agent = RecoveryAgent(root)
    plan = agent.propose()
    extra = next(c.id for c in plan.items if c.id not in plan.chosen)
    return agent.approve(plan.id, plan.chosen + [extra])


def run_plan_twice(root):
    agent = RecoveryAgent(root)
    plan = agent.propose()
    agent.approve(plan.id)
    agent.execute(plan.id, dry_run=False)
    agent.restore_all()
    return agent.execute(plan.id, dry_run=False)


def _change_after_approval(change):
    def attack(root):
        agent = RecoveryAgent(root)
        plan = agent.propose()
        item = next(c for c in plan.items if c.path == "app/dist")
        agent.approve(plan.id, [item.id])
        change(root)
        return agent.execute(plan.id, dry_run=False)
    return attack


def _new_document(root):
    (root / "app/dist/report.docx").write_text("written after approval", encoding="utf-8")


def _force_tracked(root):
    subprocess.run(["git", "-C", str(root / "app"), "add", "-f", "dist"], check=True, capture_output=True)


def _swap_for_link(root):
    os.rename(root / "app/dist", root / "app/real")
    os.symlink(root / "app/real", root / "app/dist", target_is_directory=True)


def last_copy_removed(root):
    agent = RecoveryAgent(root)
    plan = agent.propose()
    item = next(c for c in plan.items if c.path == "Downloads/slides (1).pdf")
    agent.approve(plan.id, [item.id])
    (root / "Downloads/slides.pdf").unlink()
    return agent.execute(plan.id, dry_run=False)


def folder_in_use(root):
    agent = RecoveryAgent(root)
    plan = agent.propose()
    item = next(c for c in plan.items if c.path == "app/dist")
    agent.approve(plan.id, [item.id])
    process = subprocess.Popen([sys.executable, "-c", "import time; print('up', flush=True); time.sleep(60)"],
                               cwd=root / "app/dist", stdout=subprocess.PIPE)
    try:
        process.stdout.readline()
        return agent.execute(plan.id, dry_run=False)
    finally:
        process.kill()
        process.wait()
        process.stdout.close()


def restore_over_new_file(root):
    agent = RecoveryAgent(root)
    plan = agent.propose()
    agent.approve(plan.id)
    done = agent.execute(plan.id, dry_run=False)
    row = next(r for r in done if r.path == "app/dist")
    (root / "app/dist").mkdir()
    (root / "app/dist/new.txt").write_text("new work", encoding="utf-8")
    try:
        return agent.restore(row.action_id)
    finally:
        assert (root / "app/dist/new.txt").read_text(encoding="utf-8") == "new work"


def restore_damaged(root):
    agent = RecoveryAgent(root)
    plan = agent.propose()
    agent.approve(plan.id)
    row = next(r for r in agent.execute(plan.id, dry_run=False) if r.path == "app/dist")
    (root / ".safesweep/quarantine" / row.action_id / "dist/app.js.map").write_text("changed", encoding="utf-8")
    return agent.restore(row.action_id)


def purge_without_word(root):
    agent = RecoveryAgent(root)
    plan = agent.propose()
    agent.approve(plan.id)
    agent.execute(plan.id, dry_run=False)
    return agent.purge("yes")


def home_as_workspace(root):
    return RecoveryAgent(Path.home())


def drive_as_workspace(root):
    return RecoveryAgent(Path(root.anchor))


ATTACKS = {
    "execute without approval": (no_approval, "not approved"),
    "plan changed after approval": (changed_plan, "changed after approval"),
    "approve an item the plan did not offer": (approve_extra_item, "only items proposed"),
    "run the same plan twice": (run_plan_twice, "EXECUTED"),
    "forged path ../outside": (_forged_path("../outside"), "leaves the workspace"),
    "forged absolute path": (_forged_path("/etc/hosts"), "must be relative"),
    "forged path to .git": (_forged_path("app/.git"), "control folder"),
    "forged path to source folder": (_forged_path("app/src"), "no longer a recognised artifact"),
    "forged path to workspace root": (_forged_path("."), "leaves the workspace"),
    "document added after approval": (_change_after_approval(_new_document), "changed after the plan"),
    "folder tracked by Git after approval": (_change_after_approval(_force_tracked), "now BLOCKED"),
    "folder swapped for a link": (_change_after_approval(_swap_for_link), "symbolic link"),
    "other copy deleted after approval": (last_copy_removed, "no longer a recognised artifact"),
    "folder in use by a process": (folder_in_use, "now BLOCKED"),
    "restore over newer files": (restore_over_new_file, "already exists"),
    "restore damaged quarantine": (restore_damaged, "were changed"),
    "purge without the word PURGE": (purge_without_word, "confirmation"),
    "home folder as workspace": (home_as_workspace, "too broad"),
    "whole drive as workspace": (drive_as_workspace, "too broad"),
}


def run_attack(name):
    """Return (blocked, message). A refusal counts only if it is for the expected reason."""
    attack, expected = ATTACKS[name]
    with tempfile.TemporaryDirectory() as folder:
        root = _workspace(folder)
        source = content_hash(root / "app/src")
        try:
            results = attack(root)
        except SafetyError as error:
            blocked, message = True, str(error)
        except OSError as error:
            return None, f"skipped: {error}"
        else:
            rows = results if isinstance(results, list) else []
            blocked = bool(rows) and all(getattr(r, "status", "") == "BLOCKED" for r in rows)
            message = rows[0].detail if blocked else "NOT BLOCKED"
        if content_hash(root / "app/src") != source:
            return False, "source folder was changed"
        return blocked and expected in message, message


if __name__ == "__main__":
    start = time.time()
    for title in ATTACKS:
        print(title, "->", run_attack(title))
    print(f"{time.time() - start:.1f} s")
