import os

import pytest

from safesweep.agent import RecoveryAgent


def status(agent):
    return {c.path: c.status for c in agent.scan().candidates}


def test_statuses_on_the_demo_workspace(workspace):
    root, _ = workspace
    found = status(RecoveryAgent(root))
    assert found["shop-frontend/node_modules"] == "ELIGIBLE"
    assert found["vision-lab/ml_env"] == "ELIGIBLE"
    assert found["old-widget/node_modules"] == "REVIEW"
    assert found["quick-test/venv"] == "REVIEW"
    assert found["server/today.log"] == "REVIEW"
    for path in ("static-site/dist", "thesis-tool/build", "payments/dist", "forked-lib/.venv",
                 "offline-demo/node_modules"):
        assert found[path] == "BLOCKED", path


def test_unknown_files_are_never_candidates(workspace):
    root, _ = workspace
    found = status(RecoveryAgent(root))
    assert not any(p.startswith("ml-model") for p in found)
    assert "Downloads/notes (1).pdf" not in found


def test_links_are_not_followed(seeder):
    seeder.packages("shared/node_modules", 5)
    seeder.file("app/package.json", "{}")
    try:
        os.symlink(seeder.root / "shared/node_modules", seeder.root / "app/node_modules", target_is_directory=True)
    except OSError:
        pytest.skip("links are not allowed on this system")
    scan = RecoveryAgent(seeder.root).scan()
    assert "app/node_modules" not in [c.path for c in scan.candidates]
    assert "app/node_modules" in [path for path, _ in scan.skipped]


def test_missing_git_program_fails_safe(seeder, monkeypatch):
    seeder.node_app("app", 60)
    monkeypatch.setattr("safesweep.scanner.shutil.which", lambda name: None)
    assert set(status(RecoveryAgent(seeder.root)).values()) == {"REVIEW"}


def test_unicode_and_spaces_in_names(seeder):
    seeder.python_app("میرا پروجیکٹ 1", 60)
    found = status(RecoveryAgent(seeder.root))
    assert found["میرا پروجیکٹ 1/.venv"] == "ELIGIBLE"


def test_scan_does_not_change_user_files(workspace):
    from safesweep.fsutil import content_hash
    root, _ = workspace
    before = content_hash(root / "shop-frontend")
    RecoveryAgent(root).propose()
    assert content_hash(root / "shop-frontend") == before


def test_empty_workspace(tmp_path):
    plan = RecoveryAgent(tmp_path).propose()
    assert plan.items == [] and plan.chosen == []


def test_parent_repo_that_ignores_the_workspace_is_not_evidence(tmp_path):
    from evaluation.seed import Seeder
    outer = Seeder(tmp_path, seed=1, scale=0.5)
    outer.file("repo/readme.md", "x")
    outer.git("repo", "ws/\n")
    root = tmp_path / "repo/ws"
    root.mkdir()
    Seeder(root, seed=1, scale=0.5).build_no_git("site", 60)
    item = RecoveryAgent(root).scan().candidates[0]
    assert "git_ignored" not in item.evidence
