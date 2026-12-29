# ORBIT · Satellite mission simulator

A beginner-friendly, tested satellite mission simulator with two-dimensional
gravity, Velocity Verlet integration, Earth impact detection, conservation
diagnostics, and an optional PySide6 desktop mission-control interface.
All missions are simulated using a spherical Earth in vacuum. No API keys,
accounts, paid services, or network connection are needed to run the application.

## Desktop mission control — milestone 2.6

From the repository root in Windows PowerShell, create an environment with
Python 3.11 or newer, install the desktop dependencies and launch ORBIT.
Skip the first command if you already have a virtual environment.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,gui]"
.\.venv\Scripts\python.exe -m orbit.gui
```

After activating the environment, the equivalent launch command is
`python -m orbit.gui`. Core physics and the command-line demo do not require Qt;
install only `.[dev]` if you do not want the GUI. Python 3.11+ is supported by
the project; this implementation was exercised with Python 3.13.14 and PySide6
6.12.1 on Windows.

Choose a preset or edit altitude, tangential speed, circular-speed percentage,
and physics timestep. Press **Enter** or leave the field to update the orbit.
Presets apply automatically. A running mission restarts with the new inputs
and continues playing. A paused mission stays paused at the new starting point.
Use **Apply and restart** to recalculate and pause, or use **Play**, **Pause**,
**Restart**, **Single-step**, or the timeline. Playback multipliers do not change
the physics timestep. Missions run for up to 12,000 simulated seconds, ending
at the first surface impact.

Try the **Circular Orbit** preset while paused. Change altitude from 800 km to
2,000 km and press Enter. Earth stays the same size and the cyan launch ruler
shows the change in distance from the surface. Larger trajectories zoom out
automatically to keep the entire path visible.

The orbital view includes realistic and technical Earth modes, optional
direction vectors, camera zoom, and an equal physical scale on both axes.
Earth geography is illustrative; this is an orbital-plane view, not a ground
track. On short laptop displays, scroll the configuration sidebar. Apply and restart
stays visible. Advanced Settings and Engineering Diagnostics expand on demand.

See [milestone 2.6 documentation](docs/MILESTONE_2_6.md) for the engineering
design, validation, screenshots, limits, and attribution. The realistic mode
uses a locally cached [NASA Apollo 17 photograph](https://science.nasa.gov/svs/the-blue-marble-from-apollo-17-101/)
with an offline procedural fallback.

![ORBIT desktop mission control](docs/screenshots/refined/orbit-realistic-1920.png)

## Validate the application

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe experiments/gui_validation.py
```

The default suite covers the engine, worked examples, playback and desktop
controls. If PySide6 is absent, only the widget-test module
is skipped. The validation script needs the GUI extra and reproduces eight
offscreen screenshots in `docs/screenshots/refined/` plus
`experiments/results/gui_refinement_validation.csv`.
See [Validation](VALIDATION.md) for the numerical checks and model limits.

## Windows / VS Code setup

Use Python 3.11 or newer. If `py --version` fails, install Python from
python.org, then reopen VS Code. Install Microsoft's Python extension.
Open this ORBIT folder (the folder containing pyproject.toml) in VS Code.
In its PowerShell terminal run:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m orbit
```

Using the environment's executable directly avoids PowerShell activation-policy
issues. If `py` is unavailable but `python --version` works, use `python` for
the first command. Select `.venv\Scripts\python.exe` with VS Code's
`Python: Select Interpreter` command. The Testing panel uses pytest.

## Start learning

1. Read `docs/LEARNING.md` and `src/orbit/physics.py`.
2. Run the demo, predict what doubling altitude changes, then edit
   `altitude_km` in `src/orbit/__main__.py` and run it again.
3. Derive escape speed and circular orbital energy before comparing your
   answers with the worked examples in `src/orbit/exercises.py`.
4. Run `.\.venv\Scripts\python.exe -m pytest exercise_tests -q` to check
   just those examples. They also run with the default suite.

Completed engineering milestones are documented in `docs/MILESTONE_2_3.md`
through `docs/MILESTONE_2_6.md`. The learning exercises remain independent of
the completed engine and desktop application.
