"""Actions: quarantine, restore and purge. This is the only module that changes user files."""

import json
import os
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from .fsutil import content_hash, delete_tree
from .safety import SafetyError, check_action_id, resolve_inside
from .store import digest


@dataclass
class Result:
    path: str
    status: str
    detail: str
    action_id: str = ""


class Executor:
    def __init__(self, root, store, rescan):
        self.root = Path(root)
        self.store = store
        self.rescan = rescan
        self.vault = store.folder / "quarantine"
        self._finish_interrupted()

    def _slot(self, action_id, path):
        return self.vault / check_action_id(action_id) / Path(path).name

    def _finish_interrupted(self):
        """Repair records left half-done by a crash."""
        for row in self.store.actions("MOVING") + self.store.actions("RESTORING"):
            stored = os.path.lexists(self._slot(row["id"], row["path"]))
            original = os.path.lexists(self.root / row["path"])
            if stored:
                status = "QUARANTINED"
            elif original:
                status = "RESTORED" if row["status"] == "RESTORING" else "CANCELLED"
            else:
                status = "MISSING"
            self.store.set_action(row["id"], status)
            self.store.log("repaired", f"{row['path']} -> {status}")

    def execute(self, plan_id, dry_run=True):
        row = self.store.plan_row(plan_id)
        if not row:
            raise SafetyError("unknown plan")
        if row["status"] != "APPROVED":
            raise SafetyError(f"plan is not approved (status: {row['status']})")
        if digest(row["body"]) != row["digest"]:
            self.store.log("blocked", f"plan {plan_id} was changed after approval")
            raise SafetyError("plan was changed after approval")
        plan = self.store.load_plan(plan_id)
        approved = json.loads(row["approved"])
        if not set(approved) <= set(plan.chosen):
            raise SafetyError("approval contains items that are not in the plan")
        fresh = {c.id: c for c in self.rescan().candidates}
        results = [self._quarantine(plan, item_id, fresh, approved, dry_run) for item_id in approved]
        if not dry_run:
            self.store.set_plan_status(plan_id, "EXECUTED")
        return results

    def _check(self, plan, item, fresh, approved):
        source = resolve_inside(self.root, item.path)
        seen = fresh.get(item.id)
        if not os.path.lexists(source):
            raise SafetyError("item no longer exists")
        if seen is None or seen.path != item.path:
            raise SafetyError("item is no longer a recognised artifact")
        if seen.fingerprint != item.fingerprint:
            raise SafetyError("item changed after the plan was made")
        if seen.status != "ELIGIBLE":
            raise SafetyError(f"item is now {seen.status}")
        if item.group:
            removing = {plan.item(i).path for i in approved}
            others = [p for p in plan.dup_groups[item.group] if p not in removing]
            if not any((self.root / p).is_file() and content_hash(self.root / p) == content_hash(source)
                       for p in others if p != item.path):
                raise SafetyError("no other identical copy would remain")
        return source

    def _quarantine(self, plan, item_id, fresh, approved, dry_run):
        item = plan.item(item_id)
        try:
            source = self._check(plan, item, fresh, approved)
        except (SafetyError, OSError) as error:
            self.store.log("blocked", f"{item.path}: {error}")
            return Result(item.path, "BLOCKED", str(error))
        if dry_run:
            return Result(item.path, "DRY-RUN", "would move to quarantine")
        action_id = uuid.uuid4().hex[:12]
        slot = self._slot(action_id, item.path)
        recorded = False
        try:
            before = content_hash(source)
            slot.parent.mkdir(parents=True)
            self.store.add_action(action_id, plan.id, item, before)
            recorded = True
            os.rename(source, slot)
        except OSError as error:
            if recorded:
                self.store.set_action(action_id, "CANCELLED")
            self.store.log("failed", f"{item.path}: {error}")
            return Result(item.path, "FAILED", str(error))
        self.store.set_action(action_id, "QUARANTINED")
        self.store.log("quarantined", item.path)
        return Result(item.path, "QUARANTINED", "moved, can be restored", action_id)

    def restore(self, action_id):
        row = self.store.action(check_action_id(action_id))
        if not row or row["status"] != "QUARANTINED":
            raise SafetyError("nothing to restore for this id")
        target = resolve_inside(self.root, row["path"])
        slot = self._slot(action_id, row["path"])
        if os.path.lexists(target):
            raise SafetyError("something already exists at the original location; it was not overwritten")
        if not os.path.lexists(slot):
            raise SafetyError("quarantined files are missing")
        if content_hash(slot) != row["content_hash"]:
            raise SafetyError("quarantined files were changed; restore refused")
        target.parent.mkdir(parents=True, exist_ok=True)
        self.store.set_action(action_id, "RESTORING")
        try:
            os.rename(slot, target)
        except OSError as error:
            self.store.set_action(action_id, "QUARANTINED")
            raise SafetyError(f"restore failed: {error}") from error
        self.store.set_action(action_id, "RESTORED")
        self.store.log("restored", row["path"])
        return Result(row["path"], "RESTORED", "content hash verified", action_id)

    def purge(self, confirm, older_than_days=0):
        """Permanently delete quarantined items. This is the step that frees disk space."""
        if confirm != "PURGE":
            raise SafetyError("purge needs the word PURGE as confirmation")
        limit = datetime.now() - timedelta(days=older_than_days)
        freed, results = 0, []
        for row in self.store.actions("QUARANTINED"):
            if datetime.fromisoformat(row["created"]) > limit:
                continue
            folder = self._slot(row["id"], row["path"]).parent
            try:
                delete_tree(folder)
            except OSError as error:
                self.store.log("failed", f"purge {row['path']}: {error}")
                results.append(Result(row["path"], "FAILED", str(error), row["id"]))
                continue
            self.store.set_action(row["id"], "PURGED")
            self.store.log("purged", row["path"])
            freed += row["size"]
            results.append(Result(row["path"], "PURGED", "deleted permanently", row["id"]))
        return freed, results
