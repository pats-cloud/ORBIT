import pytest

from orbit.dynamics import gravitational_acceleration
from orbit.physics import EARTH_RADIUS_M
from orbit.state import SatelliteState, circular_state


def test_signed_components():
    state = SatelliteState(-6_000_000, 8_000_000, 3_000, -4_000)
    assert state.radius() == 10_000_000
    assert state.speed() == 5_000


@pytest.mark.parametrize("height", [-10, 0, 800_000])
def test_signed_altitude(height):
    state = SatelliteState(0, EARTH_RADIUS_M + height, 0, 0)
    assert state.altitude() == height
    assert state.speed() == 0


def test_800_km_start():
    state = circular_state(800_000)
    assert (state.x, state.y, state.vx) == (7_171_000, 0, 0)
    assert state.vy == pytest.approx(7456, abs=0.5)
    ax, ay = gravitational_acceleration(state.x, state.y)
    assert ax == pytest.approx(-state.speed()**2 / state.radius())
    assert ay == 0


@pytest.mark.parametrize("index", range(4))
def test_nonfinite_component(index):
    values = [7_171_000, 0, 0, 7456]
    values[index] = float("nan")
    with pytest.raises(ValueError):
        SatelliteState(*values)


def test_center_is_invalid():
    with pytest.raises(ValueError):
        SatelliteState(0, 0, 0, 0)


def test_invalid_starting_altitude():
    with pytest.raises(ValueError):
        circular_state(-1)
