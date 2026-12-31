from safesweep.rules import RULES, classify


def test_rebuildable_dependency_is_eligible():
    assert classify({"kind:dependency", "has_recipe"})[0] == "ELIGIBLE"


def test_missing_recipe_needs_review():
    assert classify({"kind:dependency"})[0] == "REVIEW"


def test_every_hazard_overrides_recovery():
    for hazard in ("git_tracked", "has_secret", "has_user_content", "contains_repo", "in_use", "pinned"):
        assert classify({"kind:cache", hazard})[0] == "BLOCKED", hazard


def test_unreadable_git_is_not_trusted():
    assert classify({"kind:cache", "git_error"})[0] == "REVIEW"


def test_generic_folder_unknown_to_git_needs_review():
    facts = {"kind:generated", "has_recipe", "in_git_repo", "name_generic"}
    assert classify(facts)[0] == "REVIEW"
    assert classify(facts | {"git_ignored"})[0] == "ELIGIBLE"


def test_recent_log_is_kept():
    assert classify({"kind:log"})[0] == "ELIGIBLE"
    assert classify({"kind:log", "recent_log"})[0] == "REVIEW"


def test_trace_explains_the_chain():
    _, trace = classify({"kind:dependency", "has_recipe"})
    assert [step[0] for step in trace] == ["R1", "R5", "D2"]


def test_negated_facts_come_from_lower_layers():
    for rule in RULES:
        for fact in rule.absent:
            assert all(r.layer < rule.layer for r in RULES if r.adds == fact)
