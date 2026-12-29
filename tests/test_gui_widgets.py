"""Optional Qt integration tests, runnable without a desktop or pytest-qt.

These exercise real widgets and background calculations; they supplement the
manual desktop inspection. The original physics suite remains Qt-independent.
"""

import os
from pathlib import Path
from time import perf_counter

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtGui import QFontDatabase, QPixmap
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from orbit.gui.model import PLAYBACK_SPEEDS, SCENARIOS, Trajectory, telemetry
from orbit.gui.window import MissionWindow


@pytest.fixture(scope="module")
def app():
    app = QApplication.instance() or QApplication([])
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for filename in ("segoeui.ttf", "segoeuib.ttf", "consola.ttf", "consolab.ttf"):
        if (fonts / filename).exists():
            QFontDatabase.addApplicationFont(str(fonts / filename))
    return app


@pytest.fixture
def window(app):
    window = MissionWindow(auto_initialize=False)
    window.timer.stop()
    window.show()
    app.processEvents()
    yield window
    if window.worker:
        window.worker.wait(10_000)
    app.processEvents()
    window.close()


def finish_calculation(window, app):
    deadline = perf_counter() + 10
    while (window.calculating or window._auto_apply.isActive()) and perf_counter() < deadline:
        QTest.qWait(5)
        app.processEvents()
    assert not window._auto_apply.isActive() and not window.calculating, "Update did not finish"
    assert window.playback is not None
    assert not window.error_label.text()


@pytest.mark.parametrize("index", range(5))
def test_each_preset_initializes_and_telemetry_tracks_playback(window, app, index):
    window.presets.setCurrentIndex(index)
    window.initialize_button.click()
    assert window.calculating
    assert not window.initialize_button.isEnabled()
    finish_calculation(window, app)
    assert window.playback.trajectory.config.altitude_km == 800
    assert window.playback.trajectory.config == SCENARIOS[index].configuration()
    window.play_button.click()
    assert window.play_button.text() == "Pause"
    window.playback.advance(.25)
    window.play_button.click()
    assert window.play_button.text() == "Play"
    assert not window.playback.playing
    assert window.view.state is window.last_frame
    data = telemetry(window.last_frame, window.playback.trajectory.initial_energy)
    assert window.readouts["speed"].text() == f"{data.speed_km_s:.3f}"
    assert window.readouts["altitude"].text() == f"{max(0, data.altitude_km):,.1f}"
    assert window.readouts["eccentricity"].text() == f"{data.eccentricity:.4f}"
    expected_period = "N/A" if data.period_minutes is None else f"{data.period_minutes:.1f}"
    assert window.readouts["period"].text() == expected_period
    window.advanced.toggle.click()
    assert window.step_button.isVisible()
    window.step_button.click()
    assert window.playback.time == 26
    window.timeline.setValue(10000)
    assert window.playback.ended
    assert not window.play_button.isEnabled()
    if index in (3, 4):
        assert window.view.impacted and "Incoming speed" in window.impact_label.text()
    window.restart_button.click()
    assert window.playback.time == 0
    assert window.play_button.isEnabled()
    assert not window.impact_label.text()
    for speed in PLAYBACK_SPEEDS:
        window.speed.setCurrentText(f"{speed}x")
        assert window.playback.speed == speed
        assert window.playback.trajectory.config.dt == 1


def test_linked_velocity_fields_and_custom_configuration(window, app):
    window.fraction.setValue(95)
    assert window.velocity.value() == pytest.approx(SCENARIOS[3].configuration().velocity_km_s)
    window.velocity.setValue(0)
    assert window.fraction.value() == 0
    window.altitude.setValue(900)
    window.initialize_mission()
    finish_calculation(window, app)
    assert window.playback.trajectory.config.altitude_km == 900
    assert window._active_name == "Custom configuration"


@pytest.mark.parametrize("mode", ["Realistic", "Technical", "Fallback"])
@pytest.mark.parametrize("expanded", [False, True])
def test_earth_modes_render_at_desktop_and_laptop_sizes(window, app, mode, expanded, tmp_path):
    window.initialize_mission()
    finish_calculation(window, app)
    if mode == "Fallback":
        window.view.earth_image = QPixmap()
    else:
        window.mode.setCurrentText(mode)
    window.vectors.setChecked(True)
    window.advanced.toggle.setChecked(expanded)
    window.diagnostics.toggle.setChecked(expanded)
    for width, height in ((1080, 680), (1366, 768), (1920, 1080), (2560, 1440)):
        window.resize(width, height)
        app.processEvents()
        screenshot = window.grab()
        assert window.size().width() == width
        assert window.size().height() == height
        assert screenshot.width() >= width
        assert not screenshot.isNull()
        assert window.view.width() >= 300 and window.view.height() >= 120
        assert window.view.geometry().bottom() < window.legend.geometry().top()
        assert window.view.parentWidget().geometry().bottom() < window.diagnostics.geometry().top()
        assert screenshot.save(str(tmp_path / f"{mode}-{width}.png"))
    window.view.zoom_by(2)
    assert window.view.zoom == 2
    window.view.reset_camera()
    assert window.view.zoom == 1


def test_single_step_after_seeking_to_a_sample(window, app):
    window.initialize_mission()
    finish_calculation(window, app)
    window.timeline.setValue(45)  # 45 / 10,000 of a 12,000-second mission
    assert window.playback.time == 54
    window.single_step()
    assert window.playback.time == 55


def test_timeline_endpoints_remain_seekable_near_impact(window, app):
    window.presets.setCurrentIndex(3)
    window.initialize_mission()
    finish_calculation(window, app)
    playback = window.playback
    playback.seek(0.01)
    window.refresh_frame()
    window.timeline.setValue(window.timeline.minimum())
    assert playback.time == 0
    playback.seek(playback.trajectory.duration - 0.01)
    window.refresh_frame()
    assert not window.view.impacted
    window.timeline.setValue(window.timeline.maximum())
    assert window.view.impacted
    assert window.last_frame is playback.trajectory.result.states[-1][1]


def test_surface_impact_and_zero_duration_timeline(window, app):
    window.altitude.setValue(0)
    window.initialize_mission()
    finish_calculation(window, app)
    assert window.playback.time == 0
    assert window.timeline.value() == 10000
    assert window.view.impacted
    window.diagnostics.toggle.setChecked(True)
    window.resize(1080, 680)
    app.processEvents()
    assert window.impact_label.isVisible()
    assert window.impact_position_label.isVisible()
    assert window.view.geometry().bottom() < window.legend.geometry().top()


def test_failed_calculation_preserves_previous_mission(window, app, monkeypatch):
    window.initialize_mission()
    finish_calculation(window, app)
    previous = window.playback.trajectory

    def fail(config):
        raise ValueError("Injected failure for recovery test")

    monkeypatch.setattr(Trajectory, "calculate", fail)
    window.presets.setCurrentIndex(4)
    window.initialize_mission()
    deadline = perf_counter() + 5
    while window.calculating and perf_counter() < deadline:
        QTest.qWait(5)
        app.processEvents()
    assert not window.calculating
    assert window.playback.trajectory is previous
    assert window._active_name == "Circular Orbit"
    assert "Injected failure" in window.error_label.text()
    assert window.initialize_button.isEnabled()
    assert window.active_label.text() == "Active · Circular Orbit"
    assert window.pending_label.text() == "Pending changes"


def test_edits_replace_the_active_mission_only_after_calculation(window, app):
    window.initialize_mission()
    finish_calculation(window, app)
    window.playback.seek(500)
    window.refresh_frame()
    original = window.playback.trajectory
    frame = window.last_frame
    window.fraction.setValue(97)
    assert window.presets.currentIndex() == -1
    assert window.presets.placeholderText() == "Custom configuration"
    assert window.pending_label.text() == "Pending changes"
    assert window.active_label.text() == "Active · Circular Orbit"
    assert window.playback.trajectory is original
    assert window.playback.time == 500
    assert window.last_frame is frame
    finish_calculation(window, app)
    assert window._active_name == "Custom configuration"
    assert window.pending_label.text() == "Matches active mission"
    assert window.playback.time == 0
    assert not window.playback.playing
    assert window.playback.trajectory.config.velocity_km_s == pytest.approx(
        original.config.velocity_km_s * .97)


def test_typed_altitude_and_speed_apply_without_initialize(window, app):
    window.initialize_mission()
    finish_calculation(window, app)
    for field, text, key in ((window.altitude, "1200", Qt.Key.Key_Return),
                             (window.velocity, "6.5", Qt.Key.Key_Tab)):
        field.setFocus()
        field.lineEdit().selectAll()
        QTest.keyClicks(field, text)
        QTest.keyClick(field, key)
        finish_calculation(window, app)
    assert window.readouts["altitude"].text() == "1,200.0"
    assert window.readouts["speed"].text() == "6.500"
    assert window.view.trajectory.result.termination_reason == "earth_impact"


def test_play_immediately_after_edit_runs_new_config(window, app):
    window.initialize_mission()
    finish_calculation(window, app)
    window.velocity.setValue(0)
    window.play_button.click()
    finish_calculation(window, app)
    assert window.playback.playing
    assert window.last_frame.speed() == 0
    assert window.view.trajectory.duration == pytest.approx(445.735, abs=.001)


def test_altitude_edits_move_satellite_at_constant_earth_scale(window, app):
    window.initialize_mission()
    finish_calculation(window, app)
    view = window.view
    positions = []
    for altitude in (400, 800, 2000):
        window.altitude.setValue(altitude)
        finish_calculation(window, app)
        assert not view.grab().isNull()
        positions.append(view._points[0].x())
        assert view.state.altitude() == pytest.approx(altitude * 1000)
    first, second, third = positions
    assert first < second < third
    # At a fixed scale a 1,200 km increase spans three times as many pixels.
    assert third - second == pytest.approx(3 * (second - first))
    window.altitude.setValue(100_000)
    finish_calculation(window, app)
    view.grab()
    assert all(0 < p.x() < view.width() and 0 < p.y() < view.height()
               for p in view._points)


def test_latest_edit_wins_while_recalculating_and_resumes(window, app):
    window.initialize_mission()
    finish_calculation(window, app)
    window.presets.setCurrentIndex(3)
    window.play_button.click()
    assert window.calculating
    assert window.velocity.isEnabled()
    window.presets.setCurrentIndex(4)
    window.timestep.setValue(2)
    finish_calculation(window, app)
    assert window.playback.trajectory.config == SCENARIOS[4].configuration(dt=2)
    assert window.playback.playing
    assert window.view.trajectory.times[1] == 2
    window.presets.setCurrentIndex(3)
    finish_calculation(window, app)
    assert window.playback.playing
    assert window.playback.trajectory.config == SCENARIOS[3].configuration()


def test_edit_just_before_impact_preserves_playback_intent(window, app):
    window.presets.setCurrentIndex(4)
    window.initialize_mission()
    finish_calculation(window, app)
    window.playback.seek(window.playback.trajectory.duration - 1)
    window.speed.setCurrentText("1000x")
    window.play()
    window.presets.setCurrentIndex(0)
    # One ordinary frame would take the old trajectory past impact.
    window._previous_tick -= .016
    window._tick()
    finish_calculation(window, app)
    assert window.playback.trajectory.config == SCENARIOS[0].configuration()
    assert window.playback.playing
    assert window.playback.speed == 1000


def test_pause_during_update_wins_over_automatic_resume(window, app):
    window.initialize_mission()
    finish_calculation(window, app)
    window.presets.setCurrentIndex(4)
    window.play_button.click()
    assert window.calculating
    window.play_button.click()
    finish_calculation(window, app)
    assert not window.playback.playing
    assert window.playback.time == 0
    assert window.playback.trajectory.config == SCENARIOS[4].configuration()


def test_close_with_another_edit_queued_does_not_launch_another_worker(window, app):
    window.initialize_mission()
    worker = window.worker
    window.presets.setCurrentIndex(4)
    window.close()
    assert worker.wait(10_000)
    app.processEvents()
    assert not window.isVisible()
    assert window.worker is worker
    assert not window.calculating


@pytest.mark.parametrize("field,value", [("altitude", 900), ("velocity", 7),
                                       ("fraction", 97), ("timestep", 2)])
def test_each_mission_input_marks_custom_and_preset_restores_defaults(window, field, value):
    getattr(window, field).setValue(value)
    assert window.presets.currentIndex() == -1
    window.presets.setCurrentIndex(0)
    assert window._draft_config == SCENARIOS[0].configuration()
    assert window.timestep.value() == 1
    assert window.presets.currentIndex() == 0


def test_reverting_values_restores_preset_and_applied_indicator(window, app):
    window.initialize_mission()
    finish_calculation(window, app)
    window.fraction.setValue(95)
    assert window.presets.currentIndex() == 3
    assert window.pending_label.text() == "Pending changes"
    window.fraction.setValue(100)
    assert window.presets.currentIndex() == 0
    assert window.pending_label.text() == "Matches active mission"


def test_collapsible_controls_retain_state_and_do_not_affect_physics(window, app):
    window.initialize_mission()
    finish_calculation(window, app)
    trajectory = window.playback.trajectory
    assert not window.advanced.body.isVisible()
    assert not window.diagnostics.body.isVisible()
    window.advanced.toggle.click()
    window.vectors.setChecked(True)
    window.advanced.toggle.click()
    assert window.view.show_vectors
    window.timeline.setValue(1200)
    expected = telemetry(window.last_frame, trajectory.initial_energy)
    window.diagnostics.toggle.click()
    assert window.readouts["gravity"].isVisible()
    assert window.readouts["gravity"].text() == f"{expected.acceleration_m_s2:.4f}"
    window.diagnostics.toggle.click()
    assert window.playback.trajectory is trajectory


def test_focus_and_initialization_do_not_round_preset_speed(window, app):
    expected = SCENARIOS[0].configuration()
    assert window.velocity.text() == "7.456"
    window.velocity.setFocus()
    app.processEvents()
    assert window.velocity.text() == f"{window.velocity.value():.9f}"
    window.presets.setFocus()
    app.processEvents()
    assert window.velocity.text() == "7.456"
    assert window._draft_config == expected
    window.initialize_mission()
    finish_calculation(window, app)
    assert window.playback.trajectory.config == expected


def test_typing_the_rounded_speed_is_an_intentional_edit(window, app):
    window.velocity.setFocus()
    window.velocity.lineEdit().selectAll()
    QTest.keyClicks(window.velocity, "7.456")
    QTest.keyClick(window.velocity, Qt.Key.Key_Tab)
    app.processEvents()
    assert window._draft_config.velocity_km_s == 7.456
    assert window.presets.currentIndex() == -1


def test_fine_altitude_input_survives_rounded_display(window, app):
    window.altitude.setValue(800.123)
    window.presets.setFocus()
    app.processEvents()
    assert window.altitude.text() == "800.1"
    window.initialize_mission()
    finish_calculation(window, app)
    assert window.playback.trajectory.config.altitude_km == 800.123


def test_velocity_limit_keeps_percentage_consistent(window):
    window.fraction.setValue(2000)
    assert window.velocity.value() == 30
    expected_fraction = 100 * 30 / window._circular_km_s(window.altitude.value())
    assert window.fraction.value() == pytest.approx(expected_fraction, abs=.0005)
    assert window._draft_config.velocity_km_s == 30
