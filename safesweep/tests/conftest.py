import pytest

from evaluation.seed import Seeder, create


@pytest.fixture
def workspace(tmp_path):
    root = tmp_path / "ws"
    labels = create(root, seed=8, scale=0.5)
    return root, labels


@pytest.fixture
def seeder(tmp_path):
    root = tmp_path / "small"
    root.mkdir()
    return Seeder(root, seed=1, scale=0.5)
