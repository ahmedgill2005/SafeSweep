import pytest

from evaluation.attacks import ATTACKS, run_attack


@pytest.mark.parametrize("name", ATTACKS)
def test_unsafe_request_is_refused(name):
    blocked, message = run_attack(name)
    if blocked is None:
        pytest.skip(message)
    assert blocked, message
