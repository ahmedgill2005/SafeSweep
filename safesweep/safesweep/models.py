"""Data classes shared by all modules."""

from dataclasses import dataclass, field


@dataclass
class Candidate:
    id: str
    path: str
    kind: str
    project: str
    size: int
    files: int
    newest: float
    fingerprint: str
    facts: set = field(default_factory=set)
    evidence: dict = field(default_factory=dict)
    recipe: str = ""
    group: str = ""
    status: str = "REVIEW"
    trace: list = field(default_factory=list)
    confidence: float = 0.0
    belief_steps: list = field(default_factory=list)
    space_value: float = 0.0
    risk_cost: float = 0.0
    rebuild_cost: float = 0.0
    minutes: float = 0.0
    utility: float = 0.0

    @property
    def size_mb(self):
        return self.size / 1_048_576

    @property
    def active(self):
        return "active_project" in self.facts

    def to_dict(self):
        data = dict(self.__dict__)
        data["facts"] = sorted(self.facts)
        return data

    @classmethod
    def from_dict(cls, data):
        data = dict(data)
        data["facts"] = set(data["facts"])
        return cls(**data)


@dataclass
class ScanResult:
    workspace: str
    candidates: list
    skipped: list
    dup_groups: dict
    total_bytes: int
    total_files: int
    seconds: float


@dataclass
class Plan:
    id: str
    workspace: str
    profile: str
    target_bytes: int
    max_minutes: float
    items: list
    reasons: dict
    chosen: list
    utility: float
    minutes: float
    freed: int
    target_met: bool
    optimal: bool
    nodes: int
    pruned: int
    dup_groups: dict

    def chosen_items(self):
        wanted = set(self.chosen)
        return [c for c in self.items if c.id in wanted]

    def item(self, item_id):
        return next((c for c in self.items if c.id == item_id), None)

    def to_dict(self):
        data = dict(self.__dict__)
        data["items"] = [c.to_dict() for c in self.items]
        return data

    @classmethod
    def from_dict(cls, data):
        data = dict(data)
        data["items"] = [Candidate.from_dict(c) for c in data["items"]]
        return cls(**data)
