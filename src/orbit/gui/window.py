"""Desktop mission control with distinct pending inputs and active simulation data."""

from math import hypot
from time import perf_counter

from PySide6.QtCore import QSignalBlocker, QThread, QTimer, Qt
from PySide6.QtWidgets import (
    QAbstractSpinBox, QCheckBox, QComboBox, QFrame, QHBoxLayout, QLabel,
    QMainWindow, QPushButton, QScrollArea, QSlider, QVBoxLayout, QWidget,
)

from orbit.physics import EARTH_RADIUS_M, circular_speed
from orbit.gui import theme
from orbit.gui.model import (
    PLAYBACK_SPEEDS, SCENARIOS, MissionConfig, Playback, Trajectory,
    configuration_name, configurations_match, matching_scenario,
    mission_time, telemetry,
)
from orbit.gui.view import OrbitLogo, OrbitalView
from orbit.gui.widgets import Disclosure, PrecisionSpinBox


class CalculationWorker(QThread):
    """Only immutable Python physics results cross the thread boundary."""

    def __init__(self, config: MissionConfig, parent=None):
        super().__init__(parent)
        self.config = config
        self.trajectory = None
        self.error = None
        self.elapsed = 0.0

    def run(self):
        started = perf_counter()
        try:
            self.trajectory = Trajectory.calculate(self.config)
        except Exception as error:
            self.error = f"Calculation failed: {error}"
        self.elapsed = perf_counter() - started


def label(text, name=None, wrap=False):
    widget = QLabel(text)
    if name:
        widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


def button(text, callback, primary=False):
    widget = QPushButton(text)
    if primary:
        widget.setObjectName("primary")
    widget.clicked.connect(callback)
    return widget


def panel():
    frame = QFrame()
    frame.setObjectName("panel")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 18, 18, 18)
    layout.setSpacing(12)
    return frame, layout


class MissionWindow(QMainWindow):
    """Keep pending configuration separate from the active trajectory and clock."""

    def __init__(self, auto_initialize=True):
        super().__init__()
        self.setWindowTitle("ORBIT / Mission Control")
        self.setMinimumSize(1080, 680)
        self.resize(1600, 960)
        self.setStyleSheet(theme.STYLESHEET)
        self.playback: Playback | None = None
        self.worker: CalculationWorker | None = None
        self.last_frame = None
        self.calculating = False
        self._close_pending = False
        self._resume_after_update = False
        self._auto_apply = QTimer(self)
        self._auto_apply.setSingleShot(True)
        self._auto_apply.setInterval(200)
        self._auto_apply.timeout.connect(self._apply_edits)
        self._previous_tick = perf_counter()
        self._active_name = ""
        self._draft_config = SCENARIOS[0].configuration()
        self._draft_fraction = 100.0
        self.readouts = {}

        root = QWidget()
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(12)
        layout.addWidget(self._top_bar())
        middle = QHBoxLayout()
        middle.setSpacing(12)
        self.config_panel = self._configuration_panel()
        self.config_panel.setMinimumWidth(248)
        self.config_panel.setMaximumWidth(280)
        middle.addWidget(self.config_panel, 2)

        mission = QVBoxLayout()
        mission.setSpacing(8)
        mission.addWidget(self._telemetry_strip())
        mission.addWidget(self._orbital_panel(), 1)
        self.impact_label = label("", "impact", True)
        self.impact_label.hide()
        mission.addWidget(self.impact_label)
        mission.addWidget(self._diagnostics_panel())
        middle.addLayout(mission, 8)
        layout.addLayout(middle, 1)
        layout.addWidget(self._playback_panel())
        self._load_scenario(0)
        self._update_buttons()

        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(16)  # Rendering cadence is independent of physics dt.
        self.timer.timeout.connect(self._tick)
        self.timer.start()
        if auto_initialize:
            QTimer.singleShot(0, self.initialize_mission)

    def _top_bar(self):
        frame = QFrame()
        frame.setObjectName("top")
        row = QHBoxLayout(frame)
        row.setContentsMargins(16, 8, 16, 8)
        row.setSpacing(14)
        row.addWidget(OrbitLogo())
        row.addWidget(label("ORBIT", "brand"))
        row.addWidget(label("Mission Control", "muted"))
        row.addStretch()
        row.addWidget(label("SIMULATED", "section"))
        self.status_label = label("Ready", "status")
        self.status_label.setMinimumWidth(112)
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(self.status_label)
        return frame

    def _configuration_panel(self):
        frame, box = panel()
        box.addWidget(label("Mission configuration", "title"))
        box.addWidget(label("Mission preset", "muted"))
        self.presets = QComboBox()
        self.presets.setAccessibleName("Mission preset")
        self.presets.setPlaceholderText("Custom configuration")
        for scenario in SCENARIOS:
            self.presets.addItem(scenario.name)
            self.presets.setItemData(self.presets.count() - 1, scenario.description,
                                     Qt.ItemDataRole.ToolTipRole)
        self.presets.currentIndexChanged.connect(self._load_scenario)
        box.addWidget(self.presets)
        self.altitude = self._input(box, "Initial altitude", "km", 0, 100_000, 3, 1, 10)
        self.fraction = self._input(box, "Circular velocity", "%", 0, 2000, 3, 1, 1)
        self.velocity = self._input(box, "Corresponding speed", "km/s", 0, 30, 9, 3, .01)
        self.velocity.setToolTip("Edit speed directly, or set the circular-speed percentage.\n"
                                 "Focus the field to see its editable precision.")

        self.advanced = Disclosure("Advanced Settings")
        self.timestep = self._input(self.advanced.body_layout, "Physics timestep", "s",
                                   .1, 60, 2, 2, 1)
        self.vectors = QCheckBox("Show vectors")
        self.vectors.setToolTip("Velocity and gravitational acceleration directions")
        self.vectors.toggled.connect(self._toggle_vectors)
        self.advanced.body_layout.addWidget(self.vectors)
        self.step_button = button("Single-step", self.single_step)
        self.advanced.body_layout.addWidget(self.step_button)
        self.advanced.body_layout.addWidget(label(
            "The timestep sets the simulated seconds per step. Playback speed sets how fast you watch.",
            "muted", True))
        box.addWidget(self.advanced)
        box.addStretch()
        self.altitude.valueChanged.connect(self._altitude_changed)
        self.velocity.valueChanged.connect(self._velocity_changed)
        self.fraction.valueChanged.connect(self._fraction_changed)
        self.timestep.valueChanged.connect(self._timestep_changed)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setWidget(frame)
        self.advanced.toggle.toggled.connect(
            lambda expanded: QTimer.singleShot(0, lambda: scroll.ensureWidgetVisible(self.advanced.body))
            if expanded else None)
        container = QWidget()
        outer = QVBoxLayout(container)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(scroll, 1)
        footer, controls = panel()
        controls.setContentsMargins(18, 12, 18, 16)
        controls.setSpacing(10)
        self.pending_label = label("Ready to initialize", "muted", True)
        controls.addWidget(self.pending_label)
        self.error_label = label("", "error", True)
        self.error_label.hide()
        controls.addWidget(self.error_label)
        controls.addWidget(label("Press Enter or leave a field to update the orbit.", "muted", True))
        self.initialize_button = button("Apply and restart", self.initialize_mission, True)
        controls.addWidget(self.initialize_button)
        outer.addWidget(footer)
        return container

    def _input(self, layout, title, unit, low, high, precision, display, step):
        row = QHBoxLayout()
        row.addWidget(label(title, "muted"))
        row.addStretch()
        row.addWidget(label(unit, "muted"))
        layout.addLayout(row)
        field = PrecisionSpinBox(display)
        field.setDecimals(precision)
        field.setRange(low, high)
        field.setSingleStep(step)
        field.setKeyboardTracking(False)
        field.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        field.setAccessibleName(title)
        field.setToolTip(f"{low:g} to {high:g} {unit}. Focus to edit the full input precision.")
        layout.addWidget(field)
        return field

    def _metric(self, key, title, unit, diagnostic=False):
        widget = QWidget()
        widget.setObjectName("metric")
        box = QVBoxLayout(widget)
        box.setContentsMargins(12, 4, 12, 4)
        box.setSpacing(4)
        box.addWidget(label(title, "muted"))
        row = QHBoxLayout()
        row.setSpacing(6)
        value = label("—", "diagnosticNumber" if diagnostic else "number")
        value.setAccessibleName(title)
        self.readouts[key] = value
        row.addWidget(value)
        row.addWidget(label(unit, "muted"))
        row.addStretch()
        box.addLayout(row)
        return widget

    def _telemetry_strip(self):
        frame = QFrame()
        frame.setObjectName("panel")
        row = QHBoxLayout(frame)
        row.setContentsMargins(6, 8, 6, 8)
        row.setSpacing(0)
        for key, title, unit in (
            ("altitude", "Altitude", "km"), ("speed", "Speed", "km/s"),
            ("period", "Orbital period", "min"), ("eccentricity", "Eccentricity", ""),
        ):
            row.addWidget(self._metric(key, title, unit), 1)
        return frame

    def _orbital_panel(self):
        frame, box = panel()
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        header = QHBoxLayout()
        header.setContentsMargins(14, 10, 14, 10)
        header.setSpacing(6)
        self.active_label = label("Initialize a mission", "muted")
        header.addWidget(self.active_label)
        header.addStretch()
        self.mode = QComboBox()
        self.mode.addItems(["Realistic", "Technical"])
        self.mode.setAccessibleName("Earth rendering mode")
        self.mode.setMinimumWidth(112)
        header.addWidget(self.mode)
        self.view = OrbitalView()
        self.mode.currentTextChanged.connect(self.view.set_mode)
        header.addWidget(button("−", lambda: self.view.zoom_by(1 / 1.2)))
        header.addWidget(button("+", lambda: self.view.zoom_by(1.2)))
        header.addWidget(button("Reset view", self.view.reset_camera))
        box.addLayout(header)
        box.addWidget(self.view, 1)
        self.legend = label("— Traveled   ··· Predicted", "muted", True)
        self.legend.setContentsMargins(14, 7, 14, 9)
        box.addWidget(self.legend)
        return frame

    def _diagnostics_panel(self):
        self.diagnostics = Disclosure("Engineering Diagnostics")
        row = QHBoxLayout()
        row.setSpacing(0)
        for key, title, unit in (
            ("gravity", "Gravity", "m/s²"),
            ("energy", "Specific energy", "MJ/kg"),
            ("momentum", "Specific angular momentum", "m²/s"),
            ("error", "Relative energy error", ""),
        ):
            row.addWidget(self._metric(key, title, unit, diagnostic=True), 1)
        self.diagnostics.body_layout.addLayout(row)
        self.calculation_label = label("No active trajectory", "muted", True)
        self.diagnostics.body_layout.addWidget(self.calculation_label)
        self.impact_position_label = label("", "muted", True)
        self.impact_position_label.hide()
        self.diagnostics.body_layout.addWidget(self.impact_position_label)
        return self.diagnostics

    def _playback_panel(self):
        frame = QFrame()
        frame.setObjectName("playback")
        box = QVBoxLayout(frame)
        box.setContentsMargins(16, 10, 16, 12)
        box.setSpacing(10)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.play_button = button("Play", self.toggle_playback, True)
        self.play_button.setMinimumWidth(80)
        self.restart_button = button("Restart", self.restart)
        row.addWidget(self.play_button)
        row.addWidget(self.restart_button)
        self.speed = QComboBox()
        self.speed.addItems([f"{speed}x" for speed in PLAYBACK_SPEEDS])
        self.speed.setCurrentText("100x")
        self.speed.setAccessibleName("Playback speed")
        self.speed.setToolTip("Playback speed; the physics timestep does not change")
        self.speed.currentTextChanged.connect(self._speed_changed)
        row.addWidget(self.speed)
        row.addStretch()
        self.elapsed = label("00:00:00.0 / 03:20:00.0")
        self.elapsed.setStyleSheet("font-family: Consolas;")
        row.addWidget(self.elapsed)
        box.addLayout(row)
        self.timeline = QSlider(Qt.Orientation.Horizontal)
        self.timeline.setRange(0, 10000)
        self.timeline.setAccessibleName("Mission progress timeline")
        self.timeline.valueChanged.connect(self._seek)
        box.addWidget(self.timeline)
        return frame

    def _load_scenario(self, index):
        if index < 0:  # Custom configuration is a placeholder, not a sixth preset.
            return
        self._set_draft(SCENARIOS[index].configuration())

    def _set_draft(self, config):
        """Retain full calculated precision; widgets are input/display adapters."""
        self._draft_config = config
        self._draft_fraction = 100 * config.velocity_km_s / self._circular_km_s(config.altitude_km)
        for field, value in ((self.altitude, config.altitude_km),
                             (self.velocity, config.velocity_km_s),
                             (self.fraction, self._draft_fraction),
                             (self.timestep, config.dt)):
            with QSignalBlocker(field):
                field.setValue(value)
        index = matching_scenario(config)
        with QSignalBlocker(self.presets):
            self.presets.setCurrentIndex(-1 if index is None else index)
        if self.playback and not self.calculating:
            if configurations_match(config, self.playback.trajectory.config):
                self._auto_apply.stop()
            else:
                self._auto_apply.start()
            self._update_buttons()
        self._refresh_input_status()

    def _refresh_input_status(self):
        if self.calculating:
            self.pending_label.setText("Calculating…")
            return
        active = None if self.playback is None else self.playback.trajectory.config
        changed = active is not None and not configurations_match(self._draft_config, active)
        self.pending_label.setText("Ready to initialize" if active is None else
                                   "Pending changes" if changed else "Matches active mission")
        self.pending_label.setStyleSheet(f"color: {theme.WARNING if changed else theme.SECONDARY};")

    @staticmethod
    def _circular_km_s(altitude_km):
        return circular_speed(EARTH_RADIUS_M + altitude_km * 1000) / 1000

    def _velocity_changed(self, value):
        self._set_draft(MissionConfig(self._draft_config.altitude_km, value, self._draft_config.dt))

    def _fraction_changed(self, value):
        speed = min(30, self._circular_km_s(self._draft_config.altitude_km) * value / 100)
        self._set_draft(MissionConfig(self._draft_config.altitude_km, speed, self._draft_config.dt))

    def _altitude_changed(self, value):
        speed = min(30, self._circular_km_s(value) * self._draft_fraction / 100)
        self._set_draft(MissionConfig(value, speed, self._draft_config.dt))

    def _timestep_changed(self, value):
        self._set_draft(MissionConfig(self._draft_config.altitude_km,
                                     self._draft_config.velocity_km_s, value))

    def initialize_mission(self):
        if self.calculating:
            return
        try:
            for field in (self.altitude, self.velocity, self.fraction, self.timestep):
                if not field.hasAcceptableInput():
                    raise ValueError("Enter valid numbers within the input limits.")
                field.interpretText()
            config = self._draft_config
        except (TypeError, ValueError) as error:
            self.error_label.setText(str(error))
            self.error_label.show()
            return
        self._start_calculation(config, resume=False)

    def _apply_edits(self):
        # Read committed values only. A second field may still be mid-edit.
        self._start_calculation(self._draft_config, resume=self.playback.playing)

    def _start_calculation(self, config, *, resume):
        self._auto_apply.stop()
        self._resume_after_update = resume
        self.pause()
        self.calculating = True
        self.initialize_button.setEnabled(False)
        self.error_label.clear()
        self.error_label.hide()
        self.status_label.setText("Calculating")
        self._refresh_input_status()
        if self.worker:
            self.worker.deleteLater()
        self.worker = CalculationWorker(config, self)
        self.worker.finished.connect(self._worker_finished)
        self.worker.start()
        self._update_buttons()

    def _mission_ready(self, trajectory, elapsed):
        self._active_name = configuration_name(trajectory.config)
        self.active_label.setText("Active · " + self._active_name)
        self.playback = Playback(trajectory)
        self.playback.set_speed(int(self.speed.currentText()[:-1]))
        self.view.set_trajectory(trajectory)
        self.calculation_label.setText(
            f"{len(trajectory.times) - 1:,} integration steps  ·  dt {trajectory.config.dt:g} s"
            f"  ·  calculated in {elapsed:.3f} s  ·  two-body model in vacuum")

    def _mission_failed(self, message):
        self.error_label.setText(message + "\nActive mission retained." if self.playback else message)
        self.error_label.show()

    def _worker_finished(self):
        self.calculating = False
        if self._close_pending:
            self.close()
            return
        # Serialize calculations and discard stale results, including failures.
        if not configurations_match(self.worker.config, self._draft_config):
            self._start_calculation(self._draft_config, resume=self._resume_after_update)
            return
        self.initialize_button.setEnabled(True)
        if self.worker.error:
            self._mission_failed(self.worker.error)
        else:
            self._mission_ready(self.worker.trajectory, self.worker.elapsed)
            if self._resume_after_update:
                self._previous_tick = perf_counter()
                self.playback.play()
        if self.playback is None:
            self.status_label.setText("Error")
        self._refresh_input_status()
        self.refresh_frame()

    def _update_buttons(self):
        ready = self.playback is not None and not self.calculating
        for widget in (self.restart_button, self.speed, self.timeline):
            widget.setEnabled(ready)
        self.play_button.setEnabled(self.calculating or self._auto_apply.isActive()
                                    or (ready and not self.playback.ended))
        playing = self._resume_after_update if self.calculating else self.playback and self.playback.playing
        self.play_button.setText("Pause" if playing else "Play")
        self.step_button.setEnabled(ready and not self.playback.ended and not self._auto_apply.isActive())

    def toggle_playback(self):
        if self.calculating:
            self._resume_after_update = not self._resume_after_update
            self._update_buttons()
        elif self.playback and self.playback.playing:
            self.pause()
        else:
            self.play()

    def play(self):
        if self._auto_apply.isActive():
            self._start_calculation(self._draft_config, resume=True)
        elif self.playback and not self.calculating:
            self._previous_tick = perf_counter()
            self.playback.play()
            self.refresh_frame()

    def pause(self):
        if self.playback:
            self.playback.pause()
            self.refresh_frame()

    def restart(self):
        if self.playback and not self.calculating:
            self.playback.restart()
            self.refresh_frame()

    def single_step(self):
        if self.playback and not self.calculating:
            self.playback.step()
            self.refresh_frame()

    def _seek(self, value):
        if self.playback and not self.calculating:
            self.playback.pause()
            duration = self.playback.trajectory.duration
            end = self.timeline.maximum()
            # Divide last to avoid rounding a whole-second seek just below
            # its sample. Keep the exact terminal time for refined impacts.
            self.playback.seek(duration if value == end else duration * value / end)
            self.refresh_frame()

    def _speed_changed(self, text):
        if self.playback:
            self.playback.set_speed(int(text[:-1]))

    def _toggle_vectors(self, checked):
        self.view.show_vectors = checked
        self.legend.setText("— Traveled   ··· Predicted" +
                            ("   |   Green: velocity   Amber: gravity (direction only)" if checked else ""))
        self.view.update()

    def _tick(self):
        now = perf_counter()
        elapsed = now - self._previous_tick
        self._previous_tick = now
        # Freeze the old clock as soon as an edit is committed. At 1000x it
        # could otherwise hit Earth while edits are being grouped, making
        # the replacement mission lose the user's choice to keep playing.
        if (self.playback and self.playback.playing and not self.calculating
                and not self._auto_apply.isActive()):
            self.playback.advance(elapsed)
            self.refresh_frame()

    def refresh_frame(self):
        self._update_buttons()
        if not self.playback or self.calculating:
            return
        playback = self.playback
        state = playback.trajectory.state_at(playback.time)
        self.last_frame = state
        values = telemetry(state, playback.trajectory.initial_energy)
        impact = playback.ended and playback.trajectory.result.impact_time is not None
        self.view.set_frame(playback.time, state, impact)
        self.elapsed.setText(f"{mission_time(playback.time)} / {mission_time(playback.trajectory.duration)}")
        with QSignalBlocker(self.timeline):
            # Reserve each endpoint for its exact time. Otherwise a seek to
            # an already rounded slider value emits no valueChanged signal.
            end = self.timeline.maximum()
            if playback.ended:
                position = end
            elif playback.time == 0:
                position = 0
            else:
                position = round(end * playback.time / playback.trajectory.duration)
                position = min(end - 1, max(1, position))
            self.timeline.setValue(position)
        displays = {
            "altitude": f"{max(0, values.altitude_km):,.1f}",
            "speed": f"{values.speed_km_s:.3f}", "gravity": f"{values.acceleration_m_s2:.4f}",
            "period": "N/A" if values.period_minutes is None else f"{values.period_minutes:.1f}",
            "eccentricity": f"{values.eccentricity:.4f}", "energy": f"{values.energy_j_kg / 1e6:.6f}",
            "momentum": f"{values.angular_momentum_m2_s:.6e}",
            "error": "N/A (zero reference)" if values.relative_energy_error is None else f"{values.relative_energy_error:.3e}",
        }
        for name, text in displays.items():
            self.readouts[name].setText(text)
        self.status_label.setText(playback.status.title())
        color = theme.CRITICAL if impact else theme.NOMINAL if playback.playing else theme.SECONDARY
        self.status_label.setStyleSheet(f"color: {color}; font-weight: 600;")
        self.impact_label.clear()
        self.impact_label.setVisible(impact)
        self.impact_position_label.clear()
        self.impact_position_label.setVisible(impact)
        if impact:
            result = playback.trajectory.result
            x, y = result.impact_position
            speed = hypot(*result.impact_velocity) / 1000
            self.impact_label.setText(f"Contact at {result.impact_time:,.3f} s"
                                      f"  ·  Incoming speed {speed:.3f} km/s")
            self.impact_position_label.setText(
                f"Impact position (Earth-centered): x {x / 1000:,.3f} km · y {y / 1000:,.3f} km")

    def closeEvent(self, event):
        self._auto_apply.stop()
        if self.calculating:
            self._close_pending = True
            self.status_label.setText("Finishing")
            event.ignore()
        else:
            self.timer.stop()
            event.accept()
