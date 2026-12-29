"""Reproduce GUI screenshots and a five-preset engineering check without a display.

Run from the repository root: python experiments/gui_validation.py
This constructs the real Qt application widgets, not a mock drawing. Native
desktop interaction is checked separately; these images are offscreen renders.
"""

import csv
import os
from math import hypot
from pathlib import Path
from time import perf_counter

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QFontDatabase, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from orbit.gui.model import MISSION_DURATION_S, SCENARIOS, telemetry
from orbit.gui.window import MissionWindow


def initialize(window, app, index):
    window.presets.setCurrentIndex(index)
    window.initialize_button.click()
    deadline = perf_counter() + 15
    while window.calculating and perf_counter() < deadline:
        QTest.qWait(5)
        app.processEvents()
    if window.calculating or window.playback is None or window.error_label.text():
        raise RuntimeError(window.error_label.text() or "Initialization timed out")


def save_capture(window, path):
    if not window.grab().save(str(path)):
        raise RuntimeError(f"Could not save {path.name}")


def main():
    root = Path(__file__).resolve().parents[1]
    screenshots = root / "docs" / "screenshots" / "refined"
    screenshots.mkdir(parents=True, exist_ok=True)
    results = root / "experiments" / "results" / "gui_refinement_validation.csv"
    app = QApplication.instance() or QApplication([])
    # Qt's offscreen platform does not discover Windows fonts automatically.
    # Load installed fonts for representative snapshots; do not redistribute them.
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    for filename in ("segoeui.ttf", "segoeuib.ttf", "consola.ttf", "consolab.ttf"):
        if (fonts / filename).exists():
            QFontDatabase.addApplicationFont(str(fonts / filename))
    window = MissionWindow(auto_initialize=False)
    window.timer.stop()  # Deterministic screenshots, independent of wall-clock time.
    window.show()
    rows = []
    for index, scenario in enumerate(SCENARIOS):
        started = perf_counter()
        initialize(window, app, index)
        trajectory = window.playback.trajectory
        calculation = perf_counter() - started
        window.timeline.setValue(window.timeline.maximum())
        app.processEvents()
        result = trajectory.result
        if (trajectory.config != scenario.configuration() or not window.playback.ended
                or window.view.state is not result.states[-1][1]
                or window.view.state is not window.last_frame):
            raise RuntimeError(f"{scenario.name} did not display its final physics sample")
        impact = scenario.name in {"Earth Impact", "Radial Free Fall"}
        expected = "earth_impact" if impact else "duration_reached"
        if (result.termination_reason != expected or window.view.impacted != impact
                or (not impact and trajectory.duration != MISSION_DURATION_S)):
            raise RuntimeError(f"Unexpected mission outcome for {scenario.name}")
        data = telemetry(window.last_frame, trajectory.initial_energy)
        rows.append({
            "scenario": scenario.name,
            "initial_velocity_km_s": trajectory.config.velocity_km_s,
            "dt_s": trajectory.config.dt,
            "steps": len(trajectory.times) - 1,
            "termination": result.termination_reason,
            "end_time_s": trajectory.duration,
            "minimum_sampled_altitude_km": min(state.altitude() for _, state in result.states) / 1000,
            "impact_speed_km_s": "" if result.impact_velocity is None else hypot(*result.impact_velocity) / 1000,
            "final_relative_energy_error": data.relative_energy_error,
            "initialization_wall_s": calculation,
        })
    with results.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)

    initialize(window, app, 0)
    window.timeline.setValue(1850)
    for mode, width, height, filename in (
        ("Realistic", 1920, 1080, "orbit-realistic-1920.png"),
        ("Technical", 1920, 1080, "orbit-technical-1920.png"),
        ("Technical", 2560, 1440, "orbit-technical-2560.png"),
        ("Realistic", 1366, 768, "orbit-laptop-1366.png"),
        ("Technical", 1080, 680, "orbit-compact-1080.png"),
    ):
        window.mode.setCurrentText(mode)
        window.resize(width, height)
        app.processEvents()
        save_capture(window, screenshots / filename)
    window.advanced.toggle.setChecked(True)
    window.diagnostics.toggle.setChecked(True)
    window.vectors.setChecked(True)
    for width, height in ((1366, 768), (1080, 680)):
        window.resize(width, height)
        app.processEvents()
        save_capture(window, screenshots / f"orbit-engineering-{width}.png")
    window.advanced.toggle.setChecked(False)
    window.diagnostics.toggle.setChecked(False)
    window.vectors.setChecked(False)
    window.view.earth_image = QPixmap()
    window.mode.setCurrentText("Realistic")
    window.resize(1366, 768)
    app.processEvents()
    save_capture(window, screenshots / "orbit-offline-fallback.png")
    window.close()
    print(f"Verified all {len(rows)} presets; exported {results.name} and eight screenshots.")
    for row in rows:
        print(f"{row['scenario']}: {row['termination']}, {row['end_time_s']:.6f} s")


if __name__ == "__main__":
    main()
