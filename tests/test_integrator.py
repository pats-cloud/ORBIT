"""Step equations, input contracts, timing, and orbital accuracy checks."""

from dataclasses import FrozenInstanceError
from math import hypot, inf, nan

import pytest

from orbit.integrator import simulate, velocity_verlet_step
from orbit.physics import EARTH_MU_M3_S2, orbital_period
from orbit.state import SatelliteState, circular_state


def test_step_uses_both_accelerations_and_updates_both_axes(monkeypatch):
    calls = []

    def example_acceleration(x, y):
        calls.append((x, y))
        return (2.0, -1.0) if len(calls) == 1 else (-4.0, 3.0)

    monkeypatch.setattr("orbit.integrator.gravitational_acceleration", example_acceleration)
    state = SatelliteState(x=10, y=20, vx=3, vy=-4)
    result = velocity_verlet_step(state, 2)

    # x = 10 + 3*2 + (1/2)*2*4; y = 20 - 4*2 - (1/2)*4.
    assert (result.x, result.y) == (20, 10)
    # vx = 3 + (1/2)*(2 - 4)*2; vy = -4 + (1/2)*(-1 + 3)*2.
    assert (result.vx, result.vy) == (1, -2)
    assert calls == [(10, 20), (20, 10)]


def test_step_with_real_gravity_at_circular_start():
    state = circular_state(800_000)
    dt = 10
    result = velocity_verlet_step(state, dt)
    inward_acceleration = EARTH_MU_M3_S2 / state.x**2
    assert result.x == pytest.approx(state.x - 0.5 * inward_acceleration * dt**2)
    assert result.y == pytest.approx(state.vy * dt)
    assert result.vx < 0
    assert 0 < result.vy < state.vy


def test_step_preserves_input_and_returns_a_new_frozen_state():
    state = circular_state(800_000)
    before = (state.x, state.y, state.vx, state.vy)
    result = velocity_verlet_step(state, 10)
    assert result is not state
    assert (state.x, state.y, state.vx, state.vy) == before
    with pytest.raises(FrozenInstanceError):
        result.x = 0


@pytest.mark.parametrize("dt", [0, -0.0, -1, nan, inf, -inf, 10**400])
def test_invalid_numeric_timesteps(dt):
    state = circular_state(800_000)
    with pytest.raises(ValueError, match="dt"):
        velocity_verlet_step(state, dt)
    # Even a zero-duration simulation must validate its timestep.
    with pytest.raises(ValueError, match="dt"):
        simulate(state, 0, dt)


@pytest.mark.parametrize("bad", [None, "10", True, False, 1 + 2j, [10]])
def test_invalid_time_types(bad):
    state = circular_state(800_000)
    with pytest.raises(TypeError, match="dt"):
        velocity_verlet_step(state, bad)
    with pytest.raises(TypeError, match="dt"):
        simulate(state, 10, bad)
    with pytest.raises(TypeError, match="duration"):
        simulate(state, bad, 10)


@pytest.mark.parametrize("duration", [-1, nan, inf, -inf, 10**400])
def test_invalid_numeric_durations(duration):
    with pytest.raises(ValueError, match="duration"):
        simulate(circular_state(800_000), duration, 10)


@pytest.mark.parametrize("bad", [None, (1, 2, 3, 4), "state"])
def test_invalid_state_types(bad):
    with pytest.raises(TypeError, match="state"):
        velocity_verlet_step(bad, 1)
    with pytest.raises(TypeError, match="state"):
        simulate(bad, 0, 1)


def test_singular_new_position_is_rejected(monkeypatch):
    # Force x_new = 1 - 1*1 = 0; the real gravity function rejects the origin.
    from orbit.dynamics import gravitational_acceleration

    def gravity_with_zero_initial_acceleration(x, y):
        return (0, 0) if (x, y) == (1, 0) else gravitational_acceleration(x, y)

    monkeypatch.setattr(
        "orbit.integrator.gravitational_acceleration",
        gravity_with_zero_initial_acceleration,
    )
    with pytest.raises(ValueError, match="center"):
        velocity_verlet_step(SatelliteState(1, 0, -1, 0), 1)


def test_nonfinite_step_result_is_rejected():
    with pytest.raises(ValueError):
        velocity_verlet_step(circular_state(800_000), 1e308)


@pytest.mark.parametrize(
    "duration, dt, expected_times",
    [
        (0, 10, [0]),
        (10, 3, [0, 3, 6, 9, 10]),
        (1, 10, [0, 1]),
        (9, 3, [0, 3, 6, 9]),
        (0.3, 0.1, [0, 0.1, 0.2, 0.3]),
        (0.9, 0.3, [0, 0.3, 0.6, 0.9]),
        (0.07, 0.01, [0, 0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.07]),
        (1.01, 0.5, [0, 0.5, 1, 1.01]),
    ],
)
def test_simulation_timestamps_and_step_counts(duration, dt, expected_times):
    initial = circular_state(800_000)
    samples = simulate(initial, duration, dt)
    times = [time for time, state in samples]
    assert times == pytest.approx(expected_times)
    assert times[-1] == duration
    assert samples[0][1] is initial
    assert all(before < after for before, after in zip(times, times[1:]))
    assert all(time <= duration for time in times)


def test_partial_final_step_changes_state_by_the_actual_remaining_time():
    initial = circular_state(800_000)
    samples = simulate(initial, duration=25, dt=10)
    expected = velocity_verlet_step(initial, 10)
    expected = velocity_verlet_step(expected, 10)
    expected = velocity_verlet_step(expected, 5)
    assert samples[-1] == (25, expected)


def test_simulation_preserves_initial_state_and_independent_samples():
    initial = circular_state(800_000)
    before = (initial.x, initial.y, initial.vx, initial.vy)
    samples = simulate(initial, 30, 10)
    assert (initial.x, initial.y, initial.vx, initial.vy) == before
    assert len({id(state) for time, state in samples}) == len(samples)
    for time, state in samples:
        with pytest.raises(FrozenInstanceError):
            state.vx = 0


def test_circular_orbit_stays_close_to_its_initial_radius_and_energy():
    initial = circular_state(800_000)
    period = orbital_period(initial.radius())
    samples = simulate(initial, period, 10)
    initial_energy = -EARTH_MU_M3_S2 / (2 * initial.radius())
    altitude_errors = []
    energy_errors = []
    for time, state in samples:
        altitude_errors.append(abs(state.altitude() - 800_000))
        energy = 0.5 * state.speed()**2 - EARTH_MU_M3_S2 / state.radius()
        energy_errors.append(abs((energy - initial_energy) / initial_energy))
    final = samples[-1][1]
    assert max(altitude_errors) < 500  # meters over one orbit, at dt = 10 s
    assert hypot(final.x - initial.x, final.y - initial.y) < 2_000
    assert max(energy_errors) < 1e-7
    assert samples[-1][0] == period


@pytest.mark.parametrize("coarse_dt", [60, 30, 10])
def test_halving_timestep_reduces_position_error_by_about_four(coarse_dt):
    initial = circular_state(800_000)
    period = orbital_period(initial.radius())
    errors = []
    for dt in (coarse_dt, coarse_dt / 2):
        final = simulate(initial, period, dt)[-1][1]
        errors.append(hypot(final.x - initial.x, final.y - initial.y))
    assert 3.8 < errors[0] / errors[1] < 4.2
