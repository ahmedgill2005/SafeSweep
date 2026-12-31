"""Rational decisions: expected utility of quarantining an item instead of keeping it."""

import math
from dataclasses import dataclass, replace

from .knowledge import KINDS


@dataclass(frozen=True)
class Profile:
    name: str
    min_confidence: float
    max_minutes: float
    max_active: int
    risk_weight: float


PROFILES = {
    "cautious": Profile("cautious", 0.95, 15, 0, 2.0),
    "balanced": Profile("balanced", 0.85, 30, 1, 1.0),
    "aggressive": Profile("aggressive", 0.70, 90, 99, 0.5),
}


def settings_for(name, max_minutes=None):
    if name not in PROFILES:
        raise ValueError(f"unknown profile: {name}")
    if max_minutes is None:
        return PROFILES[name]
    if not 0 <= max_minutes < math.inf:
        raise ValueError("time limit must be zero or more")
    return replace(PROFILES[name], max_minutes=max_minutes)


SPACE_WEIGHT = 10
TIME_WEIGHT = 1.0
ACTIVE_FACTOR = 3


def evaluate(c, profile):
    kind = KINDS[c.kind]
    c.minutes = round(kind.base_minutes + c.size_mb / kind.mb_per_minute, 3)
    c.space_value = SPACE_WEIGHT * math.log2(1 + c.size_mb)
    c.risk_cost = profile.risk_weight * (1 - c.confidence) * kind.harm
    c.rebuild_cost = TIME_WEIGHT * c.minutes * (ACTIVE_FACTOR if c.active else 1)
    c.utility = c.space_value - c.risk_cost - c.rebuild_cost
    return c.utility
