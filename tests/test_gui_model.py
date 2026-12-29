"""Nonvisual GUI regressions. These tests do not import or require PySide6."""

from math import hypot

import pytest

from orbit.collision import simulate_until_impact
from orbit.diagnostics import total_specific_energy
from orbit.gui.model import (
    PLAYBACK_SPEEDS, SCENARIOS, Camera, MissionConfig, Playback, Trajectory,
    apsides, configuration_name, configurations_match, matching_scenario,
    mission_time, telemetry,
)
from orbit.integrator import velocity_verlet_step
from orbit.physics import EARTH_MU_M3_S2, EARTH_RADIUS_M, circular_speed
from orbit.state import SatelliteState


@pytest.fixture(scope="module")
def missions():
    return [Trajectory.calculate(scenario.configuration()) for scenario in SCENARIOS]


@pytest.mark.parametrize("index,fraction", list(enumerate((1, .98, 1.1, .95, 0))))
def test_presets_are_800_km_with_correct_speed(index, fraction):
    config = SCENARIOS[index].configuration()
    state = config.initial_state()
    assert state.altitude() == 800_000
    assert state.vy == pytest.approx(fraction * circular_speed(state.radius()))
    assert state.x > 0 and state.y == state.vx == 0
    assert config.dt == 1


@pytest.mark.parametrize("values", [
    (-1, 7, 1), (100_001, 7, 1), (800, -1, 1), (800, 31, 1),
    (800, 7, 0), (800, 7, .09), (800, 7, 61), (float("nan"), 7, 1),
    (800, float("inf"), 1), (800, 7, float("nan")),
])
def test_configuration_rejects_invalid_values(values):
    with pytest.raises(ValueError):
        MissionConfig(*values)


@pytest.mark.parametrize("values", [(True, 7, 1), (800, "7", 1), (800, 7, None)])
def test_configuration_rejects_wrong_types(values):
    with pytest.raises(TypeError):
        MissionConfig(*values)


@pytest.mark.parametrize("index,impact", list(enumerate((False, False, False, True, True))))
def test_presets_obey_engine_collision_outcomes(missions, index, impact):
    trajectory = missions[index]
    assert (trajectory.result.impact_time is not None) == impact
    assert min(state.altitude() for _, state in trajectory.result.states) >= -1e-6
    if impact:
        assert trajectory.duration == trajectory.result.impact_time
        assert trajectory.state_at(trajectory.duration).radius() == pytest.approx(EARTH_RADIUS_M)
    else:
        assert trajectory.duration == 12_000


def test_trajectory_exactly_matches_validated_engine():
    config = MissionConfig(800, 0, 60)
    trajectory = Trajectory.calculate(config)
    reference = simulate_until_impact(config.initial_state(), 12_000, 60)
    assert trajectory.result == reference


def test_interpolation_uses_verlet_curve_not_a_chord(missions):
    trajectory = missions[0]
    left = trajectory.state_at(100)
    middle = trajectory.state_at(100.4)
    # Binary floating-point subtraction need not equal the literal 0.4 exactly.
    assert middle == velocity_verlet_step(left, 100.4 - 100)
    assert trajectory.state_at(100) is trajectory.result.states[100][1]
    chord_x = left.x * .6 + trajectory.state_at(101).x * .4
    assert abs(middle.x - chord_x) > .1


@pytest.mark.parametrize("index", [3, 4])
def test_interpolated_final_interval_never_crosses_earth(missions, index):
    trajectory = missions[index]
    start = trajectory.times[-2]
    for fraction in (0, .1, .5, .9, .999, 1):
        time = start + (trajectory.duration - start) * fraction
        assert trajectory.state_at(time).altitude() >= -1e-6
    assert trajectory.state_at(1e9) is trajectory.result.states[-1][1]
    assert trajectory.state_at(-1) is trajectory.initial


@pytest.mark.parametrize("speed", PLAYBACK_SPEEDS)
def test_playback_clock_speed_does_not_change_physics(missions, speed):
    playback = Playback(missions[0])
    original = missions[0].result
    playback.set_speed(speed)
    playback.play()
    playback.advance(.25)
    assert playback.time == .25 * speed
    assert playback.trajectory.result is original
    assert playback.trajectory.config.dt == 1


def test_play_pause_restart_step_and_seek(missions):
    playback = Playback(missions[0])
    playback.play()
    playback.advance(.02)
    playback.pause()
    playback.advance(10)
    assert playback.time == 2
    playback.seek(2.7)
    playback.step()
    assert playback.time == 3 and not playback.playing
    playback.restart()
    assert playback.time == 0 and playback.status == "PAUSED"
    playback.seek(1e9)
    assert playback.ended and playback.status == "MISSION COMPLETE"
    playback.play()
    assert not playback.playing


def test_single_step_after_seeking_with_a_fractional_timestep():
    config = MissionConfig(800, 0, 0.1)
    playback = Playback(Trajectory.calculate(config))
    playback.seek(1.2)
    playback.step()
    assert playback.time == 1.3


def test_playback_stops_exactly_at_first_impact(missions):
    playback = Playback(missions[3])
    playback.play()
    playback.advance(1e6)
    assert playback.time == missions[3].result.impact_time
    assert not playback.playing and playback.status == "EARTH IMPACT"
    playback.step()
    assert playback.time == missions[3].duration


def test_surface_mission_has_zero_duration():
    trajectory = Trajectory.calculate(MissionConfig(0, 0))
    playback = Playback(trajectory)
    playback.play()
    playback.step()
    assert trajectory.duration == playback.time == 0
    assert playback.status == "EARTH IMPACT"
    assert not playback.playing


@pytest.mark.parametrize("operation,value", [("advance", -1), ("advance", float("nan")),
                                            ("seek", float("inf")), ("set_speed", 3),
                                            ("set_speed", True)])
def test_playback_rejects_invalid_inputs(missions, operation, value):
    with pytest.raises(ValueError):
        getattr(Playback(missions[0]), operation)(value)


@pytest.mark.parametrize("size", [(500, 900), (1920, 1080), (2560, 1440)])
def test_camera_equal_scaling_round_trip_and_orientation(size):
    camera = Camera(*size, 8e6, 1.5)
    center = camera.to_screen(0, 0)
    right = camera.to_screen(1e6, 0)
    up = camera.to_screen(0, 1e6)
    assert right[0] - center[0] == pytest.approx(center[1] - up[1])
    assert up[1] < center[1] < camera.to_screen(0, -1e6)[1]
    for point in ((7e6, 0), (-2e6, 3e6), (-1e6, -8e6)):
        assert camera.to_world(*camera.to_screen(*point)) == pytest.approx(point)


@pytest.mark.parametrize("values", [(0, 1, 1, 1), (1, -1, 1, 1), (1, 1, 0, 1),
                                    (1, 1, 1, float("nan"))])
def test_camera_rejects_invalid_geometry(values):
    with pytest.raises(ValueError):
        Camera(*values)


def test_telemetry_matches_same_interpolated_state(missions):
    state = missions[1].state_at(999.25)
    data = telemetry(state, missions[1].initial_energy)
    assert data.altitude_km == state.altitude() / 1000
    assert data.speed_km_s == state.speed() / 1000
    assert data.acceleration_m_s2 == pytest.approx(EARTH_MU_M3_S2 / state.radius()**2)
    assert data.energy_j_kg == total_specific_energy(state)
    assert data.angular_momentum_m2_s == state.x * state.vy - state.y * state.vx


def test_telemetry_zero_energy_reference_and_unbound_period():
    state = SatelliteState(7e6, 0, 0, 15000)
    data = telemetry(state, 0)
    assert data.relative_energy_error is None
    assert data.period_minutes is None
    assert data.eccentricity > 1


def test_apsides_are_analytical_reference_markers(missions):
    assert apsides(missions[0].initial) == ()
    assert apsides(missions[4].initial) == ()
    assert [point[0] for point in apsides(missions[3].initial)] == ["APOGEE"]
    high = dict((name, (x, y)) for name, x, y in apsides(missions[2].initial))
    assert high["PERIGEE"] == pytest.approx((EARTH_RADIUS_M + 800_000, 0))
    assert high["APOGEE"][0] < 0
    assert hypot(*high["APOGEE"]) > hypot(*high["PERIGEE"])


def test_mission_clock_does_not_wrap_hours():
    assert mission_time(3661.25) == "01:01:01.2"
    assert mission_time(90_000) == "25:00:00.0"


def test_mission_clock_carries_rounded_seconds():
    assert mission_time(59.94) == "00:00:59.9"
    assert mission_time(59.99) == "00:01:00.0"
    assert mission_time(3599.99) == "01:00:00.0"


@pytest.mark.parametrize("index", range(5))
def test_configuration_names_match_complete_presets(index):
    config = SCENARIOS[index].configuration()
    assert matching_scenario(config) == index
    assert configuration_name(config) == SCENARIOS[index].name


def test_rounded_display_values_do_not_determine_configuration_identity():
    circular = SCENARIOS[0].configuration()
    edited = MissionConfig(800, round(circular.velocity_km_s, 3), 1)
    assert matching_scenario(edited) is None
    assert configuration_name(edited) == "Custom configuration"
    assert not configurations_match(circular, edited)
    assert matching_scenario(SCENARIOS[0].configuration(dt=2)) is None
