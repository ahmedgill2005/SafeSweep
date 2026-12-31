import random
from itertools import combinations

import pytest

from evaluation.run_eval import random_items
from safesweep.models import Candidate
from safesweep.planner import greedy, solve
from safesweep.utility import Profile, evaluate


def brute_force(items, profile, groups, target):
    best = None
    for n in range(len(items) + 1):
        for chosen in combinations(items, n):
            if sum(c.minutes for c in chosen) > profile.max_minutes:
                continue
            active = {c.project for c in chosen if c.active and c.kind in ("node_modules", "venv")}
            if len(active) > profile.max_active or sum(c.size for c in chosen) < target:
                continue
            if any(sum(c.group == g for c in chosen) >= len(m) for g, m in groups.items()):
                continue
            value = sum(c.utility for c in chosen)
            best = value if best is None else max(best, value)
    return best


@pytest.mark.parametrize("seed", range(25))
def test_search_equals_brute_force(seed):
    rng = random.Random(seed)
    items = random_items(rng, 10)
    profile = Profile("t", 0.85, rng.choice([5, 12, 25]), rng.choice([0, 1, 2]), rng.choice([1, 20]))
    for c in items:
        evaluate(c, profile)
    items[0].group = items[1].group = "g"
    groups = {"g": [items[0].path, items[1].path]}
    target = rng.choice([0, 0.3, 0.6]) * sum(c.size for c in items)
    expected = brute_force(items, profile, groups, target)
    answer = solve(items, profile, groups, target)
    assert answer.optimal
    assert answer.feasible == (expected is not None)
    if expected is not None:
        assert answer.utility == pytest.approx(expected)
        assert answer.utility >= greedy(items, profile, groups).utility - 1e-6 or target


def test_blocked_kept_and_doubtful_items_are_never_chosen():
    profile = Profile("t", 0.85, 100, 5, 1)
    items = random_items(random.Random(1), 4)
    items[0].status = "BLOCKED"
    items[1].confidence = 0.5
    for c in items:
        evaluate(c, profile)
    chosen = solve(items, profile, {}, keep={items[2].id}).chosen
    assert not {items[0].id, items[1].id, items[2].id} & set(chosen)


def test_many_items_finish():
    profile = Profile("t", 0.85, 60, 3, 1)
    items = random_items(random.Random(3), 1500)
    for c in items:
        evaluate(c, profile)
    answer = solve(items, profile, {})
    assert answer.feasible and answer.minutes <= 60


def test_empty_input():
    assert solve([], Profile("t", 0.85, 10, 1, 1), {}).chosen == []
