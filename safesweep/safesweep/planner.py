"""Constraint satisfaction and optimisation: choose which items to quarantine.

Variables: one per item. Domain: {KEEP, QUARANTINE}.
"""

import sys
from dataclasses import dataclass


@dataclass
class Solution:
    chosen: list
    utility: float
    minutes: float
    freed: int
    feasible: bool
    optimal: bool
    nodes: int
    pruned: int


def allowed(c, profile, keep=()):
    """Unary constraints: remove QUARANTINE from the domain when it is not allowed."""
    return c.status == "ELIGIBLE" and c.confidence >= profile.min_confidence and c.id not in keep


def violates(c, state, profile, groups):
    if state["minutes"] + c.minutes > profile.max_minutes + 1e-9:
        return "rebuild time limit"
    active = c.active and c.kind in ("node_modules", "venv")
    if active and c.project not in state["active"] and len(state["active"]) >= profile.max_active:
        return "active project limit"
    if c.group and state["groups"].get(c.group, 0) + 1 >= len(groups[c.group]):
        return "last remaining copy"
    return None


def push(c, state):
    state["minutes"] += c.minutes
    state["utility"] += c.utility
    state["freed"] += c.size
    if c.group:
        state["groups"][c.group] = state["groups"].get(c.group, 0) + 1
    added = c.active and c.kind in ("node_modules", "venv") and c.project not in state["active"]
    if added:
        state["active"].add(c.project)
    return added


def _pop(c, state, added):
    state["minutes"] -= c.minutes
    state["utility"] -= c.utility
    state["freed"] -= c.size
    if c.group:
        state["groups"][c.group] -= 1
    if added:
        state["active"].discard(c.project)


def new_state():
    return {"minutes": 0.0, "utility": 0.0, "freed": 0, "groups": {}, "active": set()}


def _upper_bound(items, index, time_left):
    """Best utility still possible if items could be split (fractional knapsack)."""
    bound = 0.0
    for c in items[index:]:
        if c.utility <= 0:
            break
        if c.minutes <= time_left:
            bound += c.utility
            time_left -= c.minutes
        else:
            return bound + c.utility * time_left / c.minutes
    return bound


def solve(candidates, profile, groups, target=0, keep=(), node_limit=200_000):
    """Backtracking search with branch-and-bound pruning."""
    items = [c for c in candidates if allowed(c, profile, keep)]
    items.sort(key=lambda c: (c.utility <= 0, -c.utility / c.minutes, c.path))
    remaining = [0] * (len(items) + 1)
    for i in range(len(items) - 1, -1, -1):
        remaining[i] = remaining[i + 1] + items[i].size
    node_limit = min(node_limit, 20_000_000 // max(len(items), 1))
    sys.setrecursionlimit(max(sys.getrecursionlimit(), len(items) + 1000))
    best = {"utility": float("-inf"), "chosen": None, "minutes": 0.0, "freed": 0}
    count = {"nodes": 0, "pruned": 0}
    state, picked = new_state(), []

    def search(index):
        if count["nodes"] >= node_limit:
            return
        count["nodes"] += 1
        if state["freed"] + remaining[index] < target:
            count["pruned"] += 1
            return
        bound = _upper_bound(items, index, profile.max_minutes - state["minutes"])
        if state["utility"] + bound <= best["utility"] + 1e-9:
            count["pruned"] += 1
            return
        if index == len(items):
            best.update(utility=state["utility"], chosen=list(picked), minutes=state["minutes"], freed=state["freed"])
            return
        c = items[index]
        if not violates(c, state, profile, groups):
            added = push(c, state)
            picked.append(c.id)
            search(index + 1)
            picked.pop()
            _pop(c, state, added)
        search(index + 1)

    search(0)
    done = count["nodes"] < node_limit
    if best["chosen"] is None:
        return Solution([], 0.0, 0.0, 0, False, done, count["nodes"], count["pruned"])
    return Solution(best["chosen"], best["utility"], best["minutes"], best["freed"], True, done,
                    count["nodes"], count["pruned"])


def greedy(candidates, profile, groups, keep=(), per_minute=False):
    """Baseline: take the highest utility (or utility per minute) first while the limits allow it."""
    items = sorted((c for c in candidates if allowed(c, profile, keep) and c.utility > 0),
                   key=lambda c: -c.utility / (c.minutes if per_minute else 1))
    state, chosen = new_state(), []
    for c in items:
        if not violates(c, state, profile, groups):
            push(c, state)
            chosen.append(c.id)
    return Solution(chosen, state["utility"], state["minutes"], state["freed"], True, False, len(items), 0)
