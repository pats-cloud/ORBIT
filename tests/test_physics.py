import math

import pytest

from orbit.physics import (
    EARTH_RADIUS_M, circular_speed, orbital_period, radius_from_altitude,
)


def test_altitude_conversion():
    assert radius_from_altitude(400_000) == 6_771_000
    assert radius_from_altitude(0) == EARTH_RADIUS_M


def test_400_km_reference_values():
    # Rounded independent reference targets; 0.1% tolerance is intentional.
    assert circular_speed(6_771_000) == pytest.approx(7672.6, rel=0.001)
    assert orbital_period(6_771_000) == pytest.approx(5544.9, rel=0.001)


def test_simple_synthetic_system():
    # mu=32 and r=2 gives v=4 and circumference=4*pi.
    assert circular_speed(2, mu=32) == 4
    assert orbital_period(2, mu=32) == pytest.approx(math.pi)


def test_radius_scaling():
    r = 7_000_000
    assert circular_speed(4*r) == pytest.approx(circular_speed(r)/2)
    assert orbital_period(4*r) == pytest.approx(orbital_period(r)*8)


def test_mu_scaling():
    assert circular_speed(10, 4) == pytest.approx(2*circular_speed(10, 1))
    assert orbital_period(10, 4) == pytest.approx(orbital_period(10, 1)/2)


@pytest.mark.parametrize("bad", [-1, float("nan"), float("inf"), -float("inf")])
def test_invalid_altitude(bad):
    with pytest.raises(ValueError):
        radius_from_altitude(bad)


@pytest.mark.parametrize("function", [circular_speed, orbital_period])
@pytest.mark.parametrize("bad", [0, -1, float("nan"), float("inf"), -float("inf")])
def test_invalid_radius_or_mu(function, bad):
    with pytest.raises(ValueError):
        function(bad)
    with pytest.raises(ValueError):
        function(7_000_000, mu=bad)
