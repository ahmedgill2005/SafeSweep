import pytest

from safesweep.agent import RecoveryAgent
from safesweep.cli import main
from safesweep.fsutil import content_hash
from safesweep.safety import SafetyError


def tree_hashes(root):
    return {p.name: content_hash(p) for p in root.iterdir() if p.name != ".safesweep"}


def test_quarantine_and_restore_is_exact(workspace):
    root, _ = workspace
    agent = RecoveryAgent(root)
    before = tree_hashes(root)
    plan = agent.propose()
    agent.approve(plan.id)
    results = agent.execute(plan.id, dry_run=False)
    assert {r.status for r in results} == {"QUARANTINED"}
    assert tree_hashes(root) != before
    agent.restore_all()
    assert tree_hashes(root) == before


def test_dry_run_moves_nothing(workspace):
    root, _ = workspace
    agent = RecoveryAgent(root)
    before = tree_hashes(root)
    plan = agent.propose()
    agent.approve(plan.id)
    assert {r.status for r in agent.execute(plan.id)} == {"DRY-RUN"}
    assert tree_hashes(root) == before


def test_partial_approval_moves_only_those_items(workspace):
    root, _ = workspace
    agent = RecoveryAgent(root)
    plan = agent.propose()
    agent.approve(plan.id, plan.chosen[:1])
    assert len(agent.execute(plan.id, dry_run=False)) == 1
    assert len(agent.quarantined()) == 1


def test_replanning_respects_rejected_items(workspace):
    root, _ = workspace
    agent = RecoveryAgent(root)
    first = agent.propose()
    second = agent.propose(keep={first.chosen[0]})
    assert first.chosen[0] not in second.chosen
    assert second.reasons[first.chosen[0]] == "you chose to keep it"


def test_one_copy_of_each_duplicate_stays(workspace):
    root, _ = workspace
    plan = RecoveryAgent(root).propose("aggressive")
    chosen = {c.path for c in plan.chosen_items()}
    assert len(chosen & {"Downloads/photos (1).zip", "Downloads/photos (2).zip"}) == 1


def test_impossible_target_is_reported(workspace):
    root, _ = workspace
    plan = RecoveryAgent(root).propose(target_mb=50_000)
    assert not plan.target_met and plan.chosen


def test_reachable_target_is_met(workspace):
    root, _ = workspace
    plan = RecoveryAgent(root).propose(target_mb=50)
    assert plan.target_met and plan.freed >= 50 * 1_048_576


def test_purge_deletes_only_quarantine(workspace):
    root, _ = workspace
    agent = RecoveryAgent(root)
    plan = agent.propose()
    agent.approve(plan.id)
    agent.execute(plan.id, dry_run=False)
    kept = tree_hashes(root)
    assert agent.purge("PURGE", older_than_days=7)[0] == 0
    freed, _ = agent.purge("PURGE")
    assert freed == plan.freed
    assert tree_hashes(root) == kept
    assert agent.quarantined() == []


def test_crash_during_move_is_repaired(workspace):
    root, _ = workspace
    agent = RecoveryAgent(root)
    plan = agent.propose()
    agent.approve(plan.id, plan.chosen[:1])
    action = agent.execute(plan.id, dry_run=False)[0].action_id
    agent.store.set_action(action, "MOVING")
    again = RecoveryAgent(root)
    assert again.store.action(action)["status"] == "QUARANTINED"
    assert again.restore(action).status == "RESTORED"


def test_bad_action_id_is_refused(workspace):
    root, _ = workspace
    with pytest.raises(SafetyError):
        RecoveryAgent(root).restore("../../etc")


def test_cli_full_cycle(workspace, capsys):
    root, _ = workspace
    base = ["-w", str(root)]
    assert main(base + ["plan"]) == 0
    plan_id = RecoveryAgent(root).store.latest_plan_id()
    assert main(base + ["execute", plan_id, "--apply"]) == 1
    assert main(base + ["approve", plan_id]) == 0
    assert main(base + ["execute", plan_id, "--apply"]) == 0
    assert main(base + ["restore", "--all"]) == 0
    assert main(base + ["purge"]) == 1
    assert "Refused" in capsys.readouterr().out


def test_cli_interactive_run(workspace, monkeypatch):
    root, _ = workspace
    first = RecoveryAgent(root).propose().chosen[0]
    answers = iter([f"k {first}", "a"])
    monkeypatch.setattr("safesweep.cli.console.input", lambda *_: next(answers))
    assert main(["-w", str(root), "run"]) == 0
    assert first not in {c for c in RecoveryAgent(root).store.load_plan(
        RecoveryAgent(root).store.latest_plan_id()).chosen}
    assert RecoveryAgent(root).quarantined()
