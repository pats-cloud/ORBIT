"""Continuous step contact, first-impact refinement, and orbital predictions."""

from dataclasses import FrozenInstanceError
from math import acos, hypot, inf, nan, sqrt

import pytest

from orbit.collision import find_earth_impact, simulate_until_impact
from orbit.integrator import simulate, velocity_verlet_step
from orbit.physics import EARTH_MU_M3_S2, EARTH_RADIUS_M
from orbit.state import SatelliteState, circular_state


def radial_fall_time(radius):
    """Exact time to Earth from rest, from integrating conservation of energy."""
    ratio = EARTH_RADIUS_M / radius
    return sqrt(radius**3 / (2 * EARTH_MU_M3_S2)) * (
        acos(sqrt(ratio)) + sqrt(ratio * (1 - ratio))
    )


def test_stable_circular_orbit_and_backward_compatibility():
    initial = circular_state(800_000)
    result = simulate_until_impact(initial, 12_000, 1)
    assert result.termination_reason == "duration_reached"
    assert result.states[-1][0] == 12_000
    assert len(result.states) == 12_001
    assert result.impact_time is None
    assert result.impact_position is None
    assert result.impact_velocity is None
    assert min(state.altitude() for time, state in result.states) > 799_999
    # The legacy list-returning function still produces the same samples.
    assert result.states[:11] == tuple(simulate(initial, 10, 1))


@pytest.mark.parametrize("fraction", [0.99, 0.98, 0.95, 0.90, 0.75, 0.50, 0])
def test_subcircular_orbits_match_analytical_perigee(fraction):
    circular = circular_state(800_000)
    initial = SatelliteState(circular.x, 0, 0, fraction * circular.vy)
    perigee = initial.radius() * fraction**2 / (2 - fraction**2)
    expected_impact = perigee <= EARTH_RADIUS_M
    result = simulate_until_impact(initial, 12_000, 1)
    assert (result.termination_reason == "earth_impact") == expected_impact
    if expected_impact:
        assert 0 < result.impact_time < 12_000
        assert result.states[-1][0] == result.impact_time
        assert abs(hypot(*result.impact_position) - EARTH_RADIUS_M) < 1e-6
        expected_speed = sqrt(
            initial.speed()**2
            + 2 * EARTH_MU_M3_S2 * (1 / EARTH_RADIUS_M - 1 / initial.radius())
        )
        assert hypot(*result.impact_velocity) == pytest.approx(expected_speed, abs=0.02)
        assert all(state.radius() > EARTH_RADIUS_M for time, state in result.states[:-1])
    else:
        assert result.impact_time is None
        minimum_radius = min(state.radius() for time, state in result.states)
        assert minimum_radius == pytest.approx(perigee, abs=10)


def test_radial_free_fall_time_matches_exact_solution():
    initial = SatelliteState(EARTH_RADIUS_M + 800_000, 0, 0, 0)
    result = simulate_until_impact(initial, 2_000, 1)
    assert result.impact_time == pytest.approx(radial_fall_time(initial.x), rel=0, abs=0.002)
    assert result.impact_position == pytest.approx((EARTH_RADIUS_M, 0))
    assert result.impact_velocity[0] < 0
    assert result.impact_velocity[1] == 0


def test_radial_impact_time_converges_with_timestep():
    initial = SatelliteState(EARTH_RADIUS_M + 800_000, 0, 0, 0)
    exact_time = radial_fall_time(initial.x)
    coarse = simulate_until_impact(initial, 2_000, 10).impact_time
    fine = simulate_until_impact(initial, 2_000, 5).impact_time
    assert 3 < abs(coarse - exact_time) / abs(fine - exact_time) < 5


@pytest.mark.parametrize("vx, vy", [(0, 0), (100, 0), (-100, 0), (0, 8_000)])
@pytest.mark.parametrize("duration", [0, 100])
def test_initial_surface_contact_terminates_immediately(vx, vy, duration):
    initial = SatelliteState(EARTH_RADIUS_M, 0, vx, vy)
    result = simulate_until_impact(initial, duration, 1)
    assert result.termination_reason == "earth_impact"
    assert result.impact_time == 0
    assert result.impact_position == (initial.x, initial.y)
    assert result.impact_velocity == (vx, vy)
    assert result.states == ((0, initial),)
    assert find_earth_impact(initial, 1) == (0, initial)


def test_below_surface_initial_state_preserves_actual_position():
    initial = SatelliteState(0, EARTH_RADIUS_M - 100, 10, 20)
    result = simulate_until_impact(initial, 0, 1)
    assert result.termination_reason == "initial_below_surface"
    assert result.states == ((0, initial),)
    assert result.impact_time == 0
    assert result.impact_position == (initial.x, initial.y)
    assert result.impact_velocity == (10, 20)


def test_first_impact_when_both_step_endpoints_are_outside():
    initial = SatelliteState(EARTH_RADIUS_M + 800_000, 0, -30_000, 0)
    endpoint = velocity_verlet_step(initial, 500)
    assert endpoint.x < -EARTH_RADIUS_M
    assert endpoint.radius() > EARTH_RADIUS_M
    impact_time, impact = find_earth_impact(initial, 500, time_tolerance=1e-8)
    acceleration = EARTH_MU_M3_S2 / initial.x**2
    # Solve 800000 = 30000*t + acceleration*t^2/2 without cancellation.
    exact_step_time = 2 * 800_000 / (30_000 + sqrt(30_000**2 + 2 * acceleration * 800_000))
    assert impact_time == pytest.approx(exact_step_time, rel=0, abs=1e-8)
    assert impact.x == pytest.approx(EARTH_RADIUS_M)
    assert impact.y == 0
    surface_acceleration = EARTH_MU_M3_S2 / EARTH_RADIUS_M**2
    expected_vx = initial.vx - 0.5 * (acceleration + surface_acceleration) * impact_time
    assert impact.vx == pytest.approx(expected_vx, rel=0, abs=1e-8)
    result = simulate_until_impact(initial, 1_000, 500)
    assert len(result.states) == 2
    assert result.impact_time < 500
    assert result.termination_reason == "earth_impact"


@pytest.mark.parametrize("height, expected", [(0, True), (-1, True), (0.001, False)])
def test_tangent_crossing_and_close_miss_with_outside_endpoints(monkeypatch, height, expected):
    monkeypatch.setattr("orbit.collision.gravitational_acceleration", lambda x, y: (0, 0))
    initial = SatelliteState(-10_000, EARTH_RADIUS_M + height, 10_000, 0)
    assert initial.radius() > EARTH_RADIUS_M
    impact = find_earth_impact(initial, 2, time_tolerance=1e-9)
    assert (impact is not None) == expected
    if height == 0:
        assert impact[0] == pytest.approx(1, rel=0, abs=1e-9)


def test_curved_path_can_hit_when_straight_endpoint_chord_misses(monkeypatch):
    monkeypatch.setattr("orbit.collision.gravitational_acceleration", lambda x, y: (0, 40))
    initial = SatelliteState(0, EARTH_RADIUS_M + 10, 0, -40)
    # y(0) = y(2) = R + 10, but y(1) = R - 10.
    time, state = find_earth_impact(initial, 2, time_tolerance=1e-9)
    assert time == pytest.approx(1 - sqrt(0.5), rel=0, abs=1e-9)
    assert state.y == pytest.approx(EARTH_RADIUS_M)


def test_chord_intersection_does_not_falsely_flag_a_safe_curved_path():
    initial = circular_state(800_000)
    endpoint = velocity_verlet_step(initial, 2_000)
    dx, dy = endpoint.x - initial.x, endpoint.y - initial.y
    fraction = -(initial.x * dx + initial.y * dy) / (dx * dx + dy * dy)
    chord_radius = hypot(initial.x + fraction * dx, initial.y + fraction * dy)
    assert 0 < fraction < 1
    assert chord_radius < EARTH_RADIUS_M
    # For a circular start, the Verlet parabola has r(t)^2 = r0^2 + a0^2*t^4/4.
    assert find_earth_impact(initial, 2_000) is None


def test_detects_impact_before_a_singular_endpoint(monkeypatch):
    monkeypatch.setattr("orbit.collision.gravitational_acceleration", lambda x, y: (0, 0))
    initial = SatelliteState(EARTH_RADIUS_M + 100, 0, -1_000, 0)
    result = simulate_until_impact(initial, initial.x / 1_000, initial.x / 1_000)
    assert result.termination_reason == "earth_impact"
    assert result.impact_time == pytest.approx(0.1, rel=0, abs=1e-6)


@pytest.mark.parametrize("duration, dt", [(0, 1), (0.9, 0.3), (25, 10)])
def test_duration_and_partial_final_steps_match_legacy_simulation(duration, dt):
    initial = circular_state(800_000)
    result = simulate_until_impact(initial, duration, dt)
    assert result.termination_reason == "duration_reached"
    assert result.states == tuple(simulate(initial, duration, dt))
    assert result.states[-1][0] == duration


def test_impact_in_partial_final_step_and_no_postimpact_samples(monkeypatch):
    monkeypatch.setattr("orbit.collision.gravitational_acceleration", lambda x, y: (0, 0))
    initial = SatelliteState(EARTH_RADIUS_M + 100, 0, -100, 0)
    result = simulate_until_impact(initial, 1.5, 10)
    assert result.impact_time == pytest.approx(1, rel=0, abs=1e-6)
    assert len(result.states) == 2
    assert result.states[-1][0] == result.impact_time


def test_result_and_states_are_immutable_and_input_is_preserved():
    initial = circular_state(800_000)
    before = (initial.x, initial.y, initial.vx, initial.vy)
    result = simulate_until_impact(initial, 2, 1)
    assert (initial.x, initial.y, initial.vx, initial.vy) == before
    assert isinstance(result.states, tuple)
    with pytest.raises(FrozenInstanceError):
        result.impact_time = 0
    with pytest.raises(FrozenInstanceError):
        result.states[-1][1].x = 0


@pytest.mark.parametrize("ux, uy", [(1, 0), (-1, 0), (0, 1), (0, -1), (0.6, 0.8)])
def test_contact_geometry_is_rotation_invariant(ux, uy):
    radius = EARTH_RADIUS_M + 100
    initial = SatelliteState(ux * radius, uy * radius, -100 * ux, -100 * uy)
    time, state = find_earth_impact(initial, 5)
    assert 0 < time < 1
    assert (state.x, state.y) == pytest.approx(
        (ux * EARTH_RADIUS_M, uy * EARTH_RADIUS_M), rel=0, abs=1e-6
    )
    assert state.vx * ux + state.vy * uy < 0


@pytest.mark.parametrize("height", [0, -1])
def test_narrow_offcenter_contact_cannot_hide_between_samples(monkeypatch, height):
    monkeypatch.setattr("orbit.collision.gravitational_acceleration", lambda x, y: (0, 0))
    initial = SatelliteState(-123_456, EARTH_RADIUS_M + height, 1_000_000, 0)
    # Closest approach is near 0.123456 s, far from the midpoint or endpoints.
    exact_x = -sqrt(EARTH_RADIUS_M**2 - initial.y**2)
    exact_time = (exact_x - initial.x) / initial.vx
    impact_time, state = find_earth_impact(initial, 1, time_tolerance=1e-9)
    assert impact_time == pytest.approx(exact_time, rel=0, abs=1e-9)


def test_no_contact_is_reported_beyond_requested_duration():
    initial = SatelliteState(EARTH_RADIUS_M + 100, 0, -100, 0)
    result = simulate_until_impact(initial, 0.5, 10)
    assert result.termination_reason == "duration_reached"
    assert result.impact_time is None
    assert result.states[-1][0] == 0.5
    assert result.states[-1][1].altitude() > 0


def test_tighter_event_tolerance_improves_time_on_the_same_step(monkeypatch):
    monkeypatch.setattr("orbit.collision.gravitational_acceleration", lambda x, y: (0, 0))
    initial = SatelliteState(EARTH_RADIUS_M + 123, 0, -1_000, 0)
    coarse = find_earth_impact(initial, 1, time_tolerance=0.01)[0]
    fine = find_earth_impact(initial, 1, time_tolerance=1e-9)[0]
    assert abs(coarse - 0.123) < 0.005
    assert abs(fine - 0.123) < 1e-9
    assert abs(fine - 0.123) < abs(coarse - 0.123)


@pytest.mark.parametrize("bad", [0, -1, inf, -inf, nan, 10**400])
def test_invalid_positive_times(bad):
    initial = circular_state(800_000)
    with pytest.raises(ValueError):
        find_earth_impact(initial, bad)
    with pytest.raises(ValueError):
        find_earth_impact(initial, 1, time_tolerance=bad)
    with pytest.raises(ValueError):
        simulate_until_impact(initial, 0, bad)
    with pytest.raises(ValueError):
        simulate_until_impact(initial, 0, 1, time_tolerance=bad)


@pytest.mark.parametrize("bad", [-1, inf, -inf, nan, 10**400])
def test_invalid_duration(bad):
    with pytest.raises(ValueError):
        simulate_until_impact(circular_state(800_000), bad, 1)


@pytest.mark.parametrize("bad", [None, True, "1", 1j, [1]])
def test_invalid_time_types(bad):
    initial = circular_state(800_000)
    with pytest.raises(TypeError):
        find_earth_impact(initial, bad)
    with pytest.raises(TypeError):
        find_earth_impact(initial, 1, time_tolerance=bad)
    with pytest.raises(TypeError):
        simulate_until_impact(initial, bad, 1)
    with pytest.raises(TypeError):
        simulate_until_impact(initial, 0, bad)
    with pytest.raises(TypeError):
        simulate_until_impact(initial, 0, 1, time_tolerance=bad)


@pytest.mark.parametrize("bad", [None, (1, 2, 3, 4), "state"])
def test_invalid_state_types(bad):
    with pytest.raises(TypeError):
        find_earth_impact(bad, 1)
    with pytest.raises(TypeError):
        simulate_until_impact(bad, 0, 1)


def test_unrepresentable_radius_and_sweep_are_rejected():
    with pytest.raises(ValueError, match="radius"):
        simulate_until_impact(SatelliteState(1.7e308, 1.7e308, 0, 0), 0, 1)
    with pytest.raises(ValueError, match="floating-point"):
        find_earth_impact(circular_state(800_000), 1e308)
