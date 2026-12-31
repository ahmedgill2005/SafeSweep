import pytest

from safesweep.belief import posterior
from safesweep.models import Candidate
from safesweep.utility import PROFILES, evaluate, settings_for


def make(kind="build", mb=100, confidence=0.9, active=False):
    c = Candidate("x", "x", kind, "p", int(mb * 1_048_576), 1, 0, "")
    c.confidence = confidence
    if active:
        c.facts.add("active_project")
    return c


def test_no_evidence_keeps_the_prior():
    assert posterior({})[0] == 0.5


def test_posterior_matches_hand_calculation():
    p, _ = posterior({"specific_name": True, "marker_near": True})
    assert p == pytest.approx(0.85 * 0.90 / (0.85 * 0.90 + 0.10 * 0.35))


def test_bad_evidence_lowers_belief():
    assert posterior({"signature_match": False})[0] < 0.5


def test_unknown_git_status_is_skipped():
    assert len(posterior({"specific_name": True})[1]) == 1


def test_risk_and_active_projects_lower_utility():
    p = PROFILES["balanced"]
    assert evaluate(make(confidence=0.99), p) > evaluate(make(confidence=0.7), p)
    assert evaluate(make(), p) > evaluate(make(active=True), p)
    assert evaluate(make(), PROFILES["aggressive"]) > evaluate(make(), PROFILES["cautious"])


def test_bad_settings_are_refused():
    with pytest.raises(ValueError):
        settings_for("reckless")
    with pytest.raises(ValueError):
        settings_for("balanced", float("nan"))
