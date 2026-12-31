"""Logic: a small forward-chaining rule engine with explanations."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Rule:
    id: str
    layer: int
    needs: tuple
    absent: tuple
    adds: str
    why: str


RULES = [
    Rule("S1", 1, ("git_tracked",), (), "protected", "files inside are tracked by Git, so they are source material"),
    Rule("S2", 1, ("has_secret",), (), "protected", "contains a key, password or .env file"),
    Rule("S3", 1, ("has_user_content",), (), "protected", "contains files a person probably made"),
    Rule("S4", 1, ("contains_repo",), (), "protected", "contains another Git repository"),
    Rule("S5", 1, ("in_use",), (), "protected", "a running process is using it"),
    Rule("S6", 1, ("pinned",), (), "protected", "the user pinned it with .safesweepkeep"),
    Rule("S7", 1, ("git_error",), (), "uncertain", "Git status could not be read"),
    Rule("S8", 1, ("scan_error",), (), "uncertain", "some files could not be read"),
    Rule("R1", 1, ("kind:dependency", "has_recipe"), (), "rebuildable", "a manifest next to it can reinstall it"),
    Rule("R2", 1, ("kind:generated", "has_recipe"), (), "rebuildable", "a build file next to it can regenerate it"),
    Rule("R3", 1, ("kind:cache",), (), "rebuildable", "caches are recreated automatically"),
    Rule("R4", 1, ("kind:duplicate", "copy_name"), (), "redundant", "same content as another file and named like a copy"),
    Rule("R5", 1, ("rebuildable",), (), "recoverable", "it can be rebuilt"),
    Rule("R6", 1, ("redundant",), (), "recoverable", "an identical copy exists"),
    Rule("R7", 2, ("kind:log",), ("recent_log",), "recoverable", "the log has not changed for 30 days"),
    Rule("R8", 2, ("in_git_repo", "name_generic"), ("git_ignored", "git_tracked"), "uncertain",
         "generic folder name that Git neither tracks nor ignores"),
    Rule("D1", 3, ("protected",), (), "BLOCKED", "a protected item can never be moved"),
    Rule("D2", 3, ("recoverable",), ("protected", "uncertain"), "ELIGIBLE", "recoverable and no hazard was found"),
]


def infer(facts, rules=RULES):
    """Apply rules layer by layer until nothing new can be derived."""
    known = set(facts)
    trace = []
    for layer in sorted({r.layer for r in rules}):
        active = [r for r in rules if r.layer == layer]
        changed = True
        while changed:
            changed = False
            for rule in active:
                if rule.adds in known:
                    continue
                if all(f in known for f in rule.needs) and not any(f in known for f in rule.absent):
                    known.add(rule.adds)
                    trace.append([rule.id, " + ".join(rule.needs), rule.adds, rule.why])
                    changed = True
    return known, trace


def classify(facts):
    known, trace = infer(facts)
    if "BLOCKED" in known:
        return "BLOCKED", trace
    if "ELIGIBLE" in known:
        return "ELIGIBLE", trace
    return "REVIEW", trace


def blocking_reason(c):
    whys = [why for _, _, adds, why in c.trace if adds in ("protected", "uncertain")]
    if whys:
        return whys[0]
    if "recent_log" in c.facts:
        return "the log changed in the last 30 days"
    if "has_recipe" not in c.facts:
        return "no manifest or build file was found to rebuild it"
    return "no rule proves that it can be recovered"
