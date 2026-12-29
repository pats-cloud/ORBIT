"""Analytical reference states, conservation contracts, and period sampling."""

from dataclasses import FrozenInstanceError
from math import cos, inf, nan, pi, sin, sqrt

import pytest

from orbit.diagnostics import (
    absolute_conservation_error, estimate_orbital_period, orbital_eccentricity,
    relative_conservation_error, semi_major_axis, specific_angular_momentum,
    specific_kinetic_energy, specific_potential_energy, summarize_diagnostics,
    total_specific_energy,
)
from orbit.integrator import simulate
from orbit.physics import EARTH_MU_M3_S2, EARTH_RADIUS_M
from orbit.state import SatelliteState, circular_state


def test_hand_calculated_energy_and_angular_momentum():
    state = SatelliteState(3_000_000, 4_000_000, -4_000, 3_000)
    assert specific_kinetic_energy(state) == 12_500_000
    assert specific_potential_energy(state) == -EARTH_MU_M3_S2 / 5_000_000
    assert total_specific_energy(state) == 12_500_000 - EARTH_MU_M3_S2 / 5_000_000
    assert specific_angular_momentum(state) == 25_000_000_000


def test_zero_speed_and_potential_inverse_distance():
    radius = EARTH_RADIUS_M + 800_000
    initial = SatelliteState(radius, 0, 0, 0)
    farther = SatelliteState(2 * radius, 0, 0, 0)
    assert specific_kinetic_energy(initial) == 0
    assert specific_potential_energy(initial) < 0
    assert specific_potential_energy(farther) == specific_potential_energy(initial) / 2


def test_velocity_reversal_changes_only_angular_momentum_sign():
    initial = circular_state(800_000)
    reversed_state = SatelliteState(initial.x, 0, 0, -initial.vy)
    assert specific_angular_momentum(reversed_state) == -specific_angular_momentum(initial)
    assert total_specific_energy(reversed_state) == total_specific_energy(initial)
    assert orbital_eccentricity(reversed_state) == orbital_eccentricity(initial)
    assert semi_major_axis(reversed_state) == semi_major_axis(initial)


@pytest.mark.parametrize("fraction", [0, 0.5, 0.98, 0.99, 1, 1.05, 1.10, sqrt(2), 1.5])
def test_eccentricity_for_tangential_launches(fraction):
    initial = circular_state(800_000)
    state = SatelliteState(initial.x, 0, 0, fraction * initial.vy)
    assert orbital_eccentricity(state) == pytest.approx(abs(1 - fraction**2), abs=1e-14)


@pytest.mark.parametrize("fraction", [0.5, 0.98, 0.99, 1, 1.05, 1.10])
def test_bound_semimajor_axis_against_independent_formula(fraction):
    initial = circular_state(800_000)
    state = SatelliteState(initial.x, 0, 0, fraction * initial.vy)
    assert semi_major_axis(state) == pytest.approx(initial.x / (2 - fraction**2))


@pytest.mark.parametrize("fraction", [sqrt(2), 1.5, 2])
def test_unbound_or_marginal_states_have_no_elliptical_axis(fraction):
    initial = circular_state(800_000)
    state = SatelliteState(initial.x, 0, 0, fraction * initial.vy)
    assert semi_major_axis(state) is None
    assert estimate_orbital_period([(0, state), (1, state)]) is None


def test_radial_bound_state_is_not_misclassified_as_an_ellipse():
    state = SatelliteState(EARTH_RADIUS_M + 800_000, 0, -100, 0)
    assert total_specific_energy(state) < 0
    assert specific_angular_momentum(state) == 0
    assert orbital_eccentricity(state) == 1
    assert semi_major_axis(state) is None


def test_resolvably_bound_near_escape_state_still_has_an_axis():
    circular = circular_state(800_000)
    state = SatelliteState(circular.x, 0, 0, sqrt(2) * (1 - 1e-8) * circular.vy)
    assert total_specific_energy(state) < 0
    assert semi_major_axis(state) > circular.x


def test_perigee_and_apogee_have_the_same_orbital_invariants():
    axis, eccentricity = 10_000_000, 0.2
    rp, ra = axis * (1 - eccentricity), axis * (1 + eccentricity)
    vp = sqrt(EARTH_MU_M3_S2 * (2 / rp - 1 / axis))
    va = sqrt(EARTH_MU_M3_S2 * (2 / ra - 1 / axis))
    perigee = SatelliteState(rp, 0, 0, vp)
    apogee = SatelliteState(-ra, 0, 0, -va)
    for state in (perigee, apogee):
        assert total_specific_energy(state) == pytest.approx(-EARTH_MU_M3_S2 / (2 * axis))
        assert specific_angular_momentum(state) == pytest.approx(
            sqrt(EARTH_MU_M3_S2 * axis * (1 - eccentricity**2))
        )
        assert orbital_eccentricity(state) == pytest.approx(eccentricity)
        assert semi_major_axis(state) == pytest.approx(axis)


@pytest.mark.parametrize(
    "value, reference, absolute, relative",
    [(12, 10, 2, 0.2), (-12, -10, 2, 0.2), (-8, -10, 2, 0.2),
     (0, 0, 0, None), (5, 0, 5, None), (10, 10, 0, 0),
     (2e-300, 1e-300, 1e-300, 1)],
)
def test_conservation_error_conventions(value, reference, absolute, relative):
    assert absolute_conservation_error(value, reference) == pytest.approx(absolute, abs=0)
    if relative is None:
        assert relative_conservation_error(value, reference) is None
    else:
        assert relative_conservation_error(value, reference) == pytest.approx(relative)


def test_summary_matches_hand_calculated_extrema():
    radius = EARTH_RADIUS_M + 800_000
    first = SatelliteState(radius, 0, 0, 4_000)
    last = SatelliteState(2 * radius, 0, 0, 1_000)
    summary = summarize_diagnostics([(2, first), (5, last)])
    initial_energy = 8_000_000 - EARTH_MU_M3_S2 / radius
    final_energy = 500_000 - EARTH_MU_M3_S2 / (2 * radius)
    assert summary.sample_count == 2
    assert summary.duration == 3
    assert summary.initial_energy == initial_energy
    assert summary.final_energy == final_energy
    assert summary.max_absolute_energy_error == abs(final_energy - initial_energy)
    assert summary.max_relative_energy_error == abs((final_energy - initial_energy) / initial_energy)
    assert summary.initial_angular_momentum == radius * 4_000
    assert summary.final_angular_momentum == radius * 2_000
    assert summary.max_absolute_angular_momentum_error == radius * 2_000
    assert summary.max_relative_angular_momentum_error == 0.5
    assert summary.minimum_altitude == 800_000
    assert summary.maximum_altitude == 2 * radius - EARTH_RADIUS_M
    assert summary.minimum_speed == 1_000
    assert summary.maximum_speed == 4_000
    assert summary.estimated_orbital_period is None


def test_summary_checks_interior_samples_not_only_endpoints():
    initial = circular_state(800_000)
    disturbed = SatelliteState(initial.x, 0, 0, 2 * initial.vy)
    summary = summarize_diagnostics([(0, initial), (1, disturbed), (2, initial)])
    assert summary.final_energy == summary.initial_energy
    assert summary.max_absolute_energy_error > 0
    assert summary.max_relative_angular_momentum_error == 1
    assert summary.maximum_speed == 2 * initial.vy


def test_zero_energy_reference_and_zero_angular_momentum_reference():
    # At r=mu/2 and v=2, kinetic=2 and potential=-2 exactly in float arithmetic.
    parabolic = SatelliteState(EARTH_MU_M3_S2 / 2, 0, 0, 2)
    summary = summarize_diagnostics([(0, parabolic)])
    assert summary.initial_energy == 0
    assert summary.max_absolute_energy_error == 0
    assert summary.max_relative_energy_error is None
    assert summary.estimated_orbital_period is None
    changed_energy = SatelliteState(parabolic.x, 0, 0, 3)
    changed_summary = summarize_diagnostics([(0, parabolic), (1, changed_energy)])
    assert changed_summary.max_absolute_energy_error == 2.5
    assert changed_summary.max_relative_energy_error is None
    radial = SatelliteState(EARTH_RADIUS_M + 800_000, 0, -100, 0)
    changed = SatelliteState(radial.x, 0, -100, 1)
    summary = summarize_diagnostics([(0, radial), (1, changed)])
    assert summary.max_absolute_angular_momentum_error > 0
    assert summary.max_relative_angular_momentum_error is None


@pytest.mark.parametrize("direction", [-1, 1])
@pytest.mark.parametrize("initial_angle", [0, 2.9])
def test_period_estimate_from_analytical_circular_samples(direction, initial_angle):
    circular = circular_state(800_000)
    period = 2 * pi * circular.x / circular.vy
    samples = []
    for index in range(37):
        angle = initial_angle + direction * index * 2 * pi / 12
        state = SatelliteState(
            circular.x * cos(angle), circular.x * sin(angle),
            -direction * circular.vy * sin(angle), direction * circular.vy * cos(angle),
        )
        samples.append((100 + index * period / 12, state))
    assert estimate_orbital_period(samples) == pytest.approx(period, rel=0, abs=1e-8)
    summary = summarize_diagnostics(samples)
    assert summary.estimated_orbital_period == pytest.approx(period, rel=0, abs=1e-8)
    assert summary.max_relative_energy_error < 1e-14
    assert summary.max_relative_angular_momentum_error < 1e-14


def test_period_is_unavailable_for_incomplete_or_ambiguous_history():
    initial = circular_state(800_000)
    assert estimate_orbital_period([(0, initial)]) is None
    assert estimate_orbital_period(simulate(initial, 100, 1)) is None
    opposite = SatelliteState(-initial.x, 0, 0, -initial.vy)
    assert estimate_orbital_period([(0, initial), (10, opposite)]) is None
    backwards = SatelliteState(initial.x, -100, 0, initial.vy)
    assert estimate_orbital_period([(0, initial), (1, backwards)]) is None


def test_period_from_analytical_ellipse_with_nonuniform_time_samples():
    axis, eccentricity = 10_000_000, 0.3
    mean_motion = sqrt(EARTH_MU_M3_S2 / axis**3)
    period = 2 * pi / mean_motion
    samples = []
    for index in range(73):
        anomaly = index * 2 * pi / 24
        radius = axis * (1 - eccentricity * cos(anomaly))
        state = SatelliteState(
            axis * (cos(anomaly) - eccentricity),
            axis * sqrt(1 - eccentricity**2) * sin(anomaly),
            -sqrt(EARTH_MU_M3_S2 * axis) * sin(anomaly) / radius,
            sqrt(EARTH_MU_M3_S2 * axis * (1 - eccentricity**2)) * cos(anomaly) / radius,
        )
        time = (anomaly - eccentricity * sin(anomaly)) / mean_motion
        samples.append((time, state))
    assert estimate_orbital_period(samples) == pytest.approx(period, rel=0, abs=1e-8)


def test_summary_accepts_collision_result_history():
    from orbit.collision import simulate_until_impact

    initial = SatelliteState(EARTH_RADIUS_M + 100, 0, -100, 0)
    result = simulate_until_impact(initial, 5, 1)
    summary = summarize_diagnostics(result.states)
    assert summary.duration == result.impact_time
    assert summary.minimum_altitude == pytest.approx(0, abs=1e-6)
    assert summary.estimated_orbital_period is None
    assert summary.max_relative_angular_momentum_error is None


def test_real_simulation_conserves_invariants_over_multiple_periods():
    initial = circular_state(800_000)
    period = 2 * pi * initial.x / initial.vy
    summary = summarize_diagnostics(simulate(initial, 3 * period, 10))
    assert summary.max_relative_energy_error < 1e-7
    assert summary.max_relative_angular_momentum_error < 1e-12
    assert summary.estimated_orbital_period == pytest.approx(period, rel=1e-3)


def test_summary_accepts_generator_and_preserves_input():
    state = circular_state(800_000)
    before = (state.x, state.y, state.vx, state.vy)
    summary = summarize_diagnostics((sample for sample in [(0, state)]))
    assert (state.x, state.y, state.vx, state.vy) == before
    assert summary.duration == 0
    assert summary.max_relative_energy_error == 0
    with pytest.raises(FrozenInstanceError):
        summary.initial_energy = 0


@pytest.mark.parametrize("times", [[], [-1], [nan], [inf], [0, 0], [2, 1]])
def test_invalid_sample_times(times):
    samples = [(time, circular_state(800_000)) for time in times]
    with pytest.raises(ValueError):
        summarize_diagnostics(samples)
    with pytest.raises(ValueError):
        estimate_orbital_period(samples)


@pytest.mark.parametrize("bad", [None, True, "0", 1j])
def test_invalid_timestamp_types(bad):
    with pytest.raises(TypeError):
        summarize_diagnostics([(bad, circular_state(800_000))])


@pytest.mark.parametrize("bad", [nan, inf, -inf, 10**400])
def test_nonfinite_error_inputs(bad):
    for function in (absolute_conservation_error, relative_conservation_error):
        with pytest.raises(ValueError):
            function(bad, 1)
        with pytest.raises(ValueError):
            function(1, bad)


@pytest.mark.parametrize("bad", [None, True, "1", 1j])
def test_unsupported_error_input_types(bad):
    for function in (absolute_conservation_error, relative_conservation_error):
        with pytest.raises(TypeError):
            function(bad, 1)
        with pytest.raises(TypeError):
            function(1, bad)


@pytest.mark.parametrize(
    "function", [specific_kinetic_energy, specific_potential_energy,
                 total_specific_energy, specific_angular_momentum,
                 orbital_eccentricity, semi_major_axis],
)
def test_invalid_state_types(function):
    with pytest.raises(TypeError):
        function(None)


def test_invalid_sample_state_and_unrepresentable_diagnostics():
    with pytest.raises(TypeError):
        summarize_diagnostics([(0, None)])
    with pytest.raises(ValueError):
        specific_potential_energy(SatelliteState(1.7e308, 1.7e308, 0, 0))
    with pytest.raises(ValueError):
        specific_kinetic_energy(SatelliteState(7_000_000, 0, 1e308, 0))
    with pytest.raises(ValueError):
        specific_angular_momentum(SatelliteState(1e308, 0, 0, 1e308))
    with pytest.raises(ValueError):
        absolute_conservation_error(1e308, -1e308)
    with pytest.raises(ValueError):
        relative_conservation_error(1e308, 1e-308)
