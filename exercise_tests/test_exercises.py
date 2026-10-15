"""Run explicitly when ready: python -m pytest exercise_tests -q.

These tests deliberately FAIL until you implement the exercises. They are
outside default discovery so the working core can be checked independently.
"""
import math
import pytest
from orbit.exercises import escape_speed, specific_orbital_energy
from orbit.physics import circular_speed


def test_escape_speed():
    assert escape_speed(2, 32) == pytest.approx(math.sqrt(32))
    assert escape_speed(7_000_000) == pytest.approx(math.sqrt(2)*circular_speed(7_000_000))


def test_energy():
    assert specific_orbital_energy(2, 32) == -8
    assert specific_orbital_energy(4, 32) == -4


@pytest.mark.parametrize("function", [escape_speed, specific_orbital_energy])
@pytest.mark.parametrize("bad", [0, -1, float("nan"), float("inf"), -float("inf")])
def test_reject_bad_inputs(function, bad):
    with pytest.raises(ValueError):
        function(bad)
    with pytest.raises(ValueError):
        function(2, bad)
