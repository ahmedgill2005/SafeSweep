"""The agent: perceive, reason, decide, ask for approval, act."""

import uuid

from .belief import posterior
from .executor import Executor
from .models import Plan
from .planner import allowed, new_state, push, solve, violates
from .rules import blocking_reason, classify
from .safety import SafetyError, check_workspace
from .scanner import scan_workspace
from .store import Store
from .utility import PROFILES, evaluate, settings_for

PEAS = {
    "Performance": "space recovered, correct recommendations, zero unsafe actions, low rebuild time",
    "Environment": "one user-selected folder: partially observable, dynamic, sequential, discrete",
    "Actuators": "propose plan, move to quarantine, restore, purge after typed confirmation",
    "Sensors": "file metadata, file names and types, SHA-256 hashes, Git status, running processes",
}


def analyse(scan, profile):
    """Run logic, Bayesian update and utility on every candidate."""
    for c in scan.candidates:
        c.status, c.trace = classify(c.facts)
        c.confidence, c.belief_steps = posterior(c.evidence)
        evaluate(c, profile)
    return scan


def explain_choice(candidates, chosen, profile, groups, keep):
    state, picked = new_state(), set(chosen)
    for c in candidates:
        if c.id in picked:
            push(c, state)
    reasons = {}
    for c in candidates:
        if c.id in picked:
            reasons[c.id] = "selected"
        elif c.id in keep:
            reasons[c.id] = "you chose to keep it"
        elif c.status != "ELIGIBLE":
            reasons[c.id] = blocking_reason(c)
        elif not allowed(c, profile, keep):
            reasons[c.id] = f"confidence {c.confidence:.0%} is below the {profile.min_confidence:.0%} limit"
        elif c.utility <= 0:
            reasons[c.id] = "not worth it: cost is higher than the space gained"
        else:
            reasons[c.id] = f"left out by constraint: {violates(c, state, profile, groups) or 'better combination found'}"
    return reasons


class RecoveryAgent:
    def __init__(self, workspace):
        self.root = check_workspace(workspace)
        self.store = Store(self.root)
        self.executor = Executor(self.root, self.store, lambda: self.scan())

    def scan(self, profile="balanced"):
        return analyse(scan_workspace(self.root), PROFILES[profile])

    def propose(self, profile="balanced", target_mb=0, keep=(), max_minutes=None, save=True):
        settings, keep = settings_for(profile, max_minutes), set(keep)
        if not 0 <= target_mb < float("inf"):
            raise ValueError("target must be zero or more")
        target = int(target_mb * 1_048_576)
        scan = self.scan(profile)
        items = scan.candidates
        answer = solve(items, settings, scan.dup_groups, target, keep)
        met = answer.feasible
        if not met:
            answer = solve(items, settings, scan.dup_groups, 0, keep)
        plan = Plan(
            id=uuid.uuid4().hex[:8], workspace=str(self.root), profile=profile, target_bytes=target, max_minutes=settings.max_minutes,
            items=sorted(items, key=lambda c: -c.utility),
            reasons=explain_choice(items, answer.chosen, settings, scan.dup_groups, keep),
            chosen=answer.chosen, utility=answer.utility, minutes=answer.minutes, freed=answer.freed,
            target_met=met, optimal=answer.optimal, nodes=answer.nodes, pruned=answer.pruned,
            dup_groups=scan.dup_groups,
        )
        if save:
            self.store.save_plan(plan)
            self.store.log("planned", f"plan {plan.id}: {len(plan.chosen)} items, profile {profile}")
        return plan

    def approve(self, plan_id, ids=None):
        row = self.store.plan_row(plan_id)
        if not row:
            raise SafetyError("unknown plan")
        if row["status"] != "PROPOSED":
            raise SafetyError(f"plan cannot be approved (status: {row['status']})")
        plan = self.store.load_plan(plan_id)
        ids = set(plan.chosen if ids is None else ids)
        if not ids:
            raise SafetyError("nothing was selected")
        if not ids <= set(plan.chosen):
            raise SafetyError("only items proposed by the plan can be approved")
        self.store.approve(plan_id, row["body"], ids)
        self.store.log("approved", f"plan {plan_id}: {len(ids)} items")
        return sorted(ids)

    def execute(self, plan_id, dry_run=True):
        return self.executor.execute(plan_id, dry_run)

    def quarantined(self):
        return self.store.actions("QUARANTINED")

    def restore(self, action_id):
        return self.executor.restore(action_id)

    def restore_all(self):
        return [self.restore(row["id"]) for row in self.quarantined()]

    def purge(self, confirm, older_than_days=0):
        return self.executor.purge(confirm, older_than_days)
