# Milestone 2.6 — Interactive Orbital Visualization

ORBIT now provides a PySide6 / QPainter desktop application built around the
existing numerical engine. This is an educational, simulated mission-control
interface; it does not receive live spacecraft data. The design and ORBIT ring
mark are original. No corporate logos, affiliation, or endorsement are implied.

## Installation and launch

### Current desktop refinement verification

The current interface uses a telemetry strip, collapsible Advanced Settings
and Engineering Diagnostics, and a scrollable configuration panel. Rendering
mode and camera controls sit above the orbital view; vectors are under Advanced
Settings. Older screenshots and the implementation record below describe the
original layout.

The latest local review passed **329 tests** (18.13 s). Input tests cover
typed edits, Play immediately after an edit, changing presets during a
calculation, and the rendered positions at 400, 800 and 2,000 km. The
Windows app also showed the satellite moving outward against a fixed Earth
after changing the circular launch altitude from 800 to 2,000 km and pressing
Enter. Playback tests cover
clock rounding at minute and hour boundaries, seeking to exact start and
impact times, and single-stepping after a seek with whole or fractional timesteps.
The earlier layout fix resolved an overlap
between the orbital canvas and legend at 1080×680 when surface impact and
expanded diagnostics were both visible, by allowing the canvas to shrink
within the available height. The existing regression test exercises this case.
All five presets passed `experiments/gui_validation.py`; current results are in
`experiments/results/gui_refinement_validation.csv`, with eight reproducible
offscreen screenshots under `docs/screenshots/refined/`.

Preset inputs now retain full calculated precision independently of display
rounding. Pending edits are distinguished from the active mission, and changing
the timestep also makes a preset a custom configuration.

Run from the repository root in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev,gui]"
.\.venv\Scripts\python.exe -m orbit.gui
```

With an activated environment, use `python -m orbit.gui`. The existing
`python -m orbit` command remains available and unchanged. `PySide6>=6.8,<7`
is an optional `gui` extra; the engine has no GUI dependency. Installation was
verified with Python 3.13.14, PySide6 6.12.1, and pytest 9.1.1 on Windows.
PySide6 installs its own Qt component packages; ORBIT does not use WebEngine,
plotting libraries, NumPy, or an embedded browser.

## Preserving the existing project

Before implementation, all **238 existing core tests passed in 0.74 s**.
Milestone 2.5 was reviewed and checkpointed locally in commit
`115cda7956dc1cce76aad6d4ffcfd5798cf10343`:

> Add conservation diagnostics and ten-orbit validation study

The checkpoint contains exactly these six milestone 2.5 files:

- `src/orbit/diagnostics.py`
- `tests/test_diagnostics.py`
- `experiments/conservation_analysis.py`
- `experiments/results/conservation_analysis.csv`
- `experiments/results/conservation_energy_by_orbit.csv`
- `docs/MILESTONE_2_5.md`

The pre-existing `.vscode/settings.json` and `src/orbit/__main__.py` edits were
excluded and preserved byte-for-byte. No existing engine module or existing
test was changed. Work remains on `feature/orbital-engine`. Milestone 2.6 is
uncommitted. Nothing was pushed or merged, and `main` was not modified.

## Operating the interface

1. Choose a preset, or enter altitude and tangential velocity. Velocity and
   circular-speed percentage update one another. Changing altitude preserves
   the selected percentage and recalculates speed.
2. Press **Enter** or move focus out of the field. Edits and presets trigger
   a background calculation automatically. The new mission starts at time zero
   and resumes if playback was running. **Apply and restart** recalculates
   immediately and pauses at the start.
3. Use **Play** and **Pause** to control the mission clock. **Restart** returns
   to the initial state and pauses. **Single-step** pauses and selects the next
   stored physics sample, including a partial final impact step.
4. Select 1x, 10x, 50x, 100x, 500x, or 1000x. The timeline supports seeking;
   scrubbing pauses playback. A finished mission must be restarted to play again.
5. Choose **Realistic** or **Technical**, toggle direction vectors, and zoom
   using the buttons or mouse wheel. **Reset view** restores the default scale
   for this mission. Toggle vectors under **Advanced Settings**.

Each mission has a 12,000 s horizon or stops at the first detected surface
contact. GUI input limits are 0–100,000 km altitude, 0–30 km/s tangential speed,
and 0.1–60 s timestep. These bound desktop memory and calculation time; they do
not restrict the reusable engine. The default timestep is 1 s. Spinboxes enforce
numeric ranges, and the independent configuration model rejects wrong types,
booleans, NaN, infinity, and out-of-range values. Surface starts terminate at t=0.
Below-surface starts are disallowed by the GUI.

The **Apply and restart** button stays visible on short displays. The
configuration panel scrolls independently. The minimum window is 1080×680
device-independent pixels; 1920×1080 and 2560×1440 layouts are supported.

## How rendering and physics interact

The GUI never substitutes an ellipse animation for orbital dynamics:

```text
Mission inputs (km, km/s) -> convert to SI -> immutable SatelliteState
    -> worker: simulate_until_impact(initial, 12000, dt)
    -> existing Velocity Verlet + first-contact refinement
    -> immutable SimulationResult with timestamped states
    -> Playback selects mission time
    -> one interpolated SatelliteState -> QPainter AND telemetry
```

`CalculationWorker` is a `QThread` that calls the existing collision-aware
simulator. Only Python data crosses back to the GUI thread; the worker never
touches Qt widgets. Quick edits are grouped for 200 ms. During a calculation,
inputs remain editable. If they change, the old result is discarded and the
latest configuration runs next. A failed update retains
the previous trajectory and name and exposes an error. Closing during a bounded
calculation waits for it to finish before destroying the thread.

A precise Qt timer requests a frame every 16 ms, targeting approximately
60 FPS. The clock advances by measured wall time multiplied by playback speed.
Physics samples still have the configured timestep, independent of rendering
frequency. A late frame skips display instants, not integration steps.

For an intermediate time, binary search finds the preceding sample. Calling
`velocity_verlet_step(left_state, elapsed_since_left)` evaluates

`r(t + tau) = r(t) + v(t) tau + 0.5 a(t) tau²`.

This is the same quadratic position curve used by the engine's between-step
collision detection. It avoids a straight chord cutting through Earth during
a near-surface pass. Velocity is estimated by that partial Verlet step, and
all telemetry uses this same intermediate state. Exact sample times return
the stored state. Interpolation is a numerical estimate, not an exact Kepler
solution; tiny velocity/diagnostic differences at sample boundaries are possible.
The terminal timestamp always returns the engine's refined contact state.

At impact the clock clamps to the engine's impact time and stops. The spacecraft
symbol is replaced by a surface marker. The panel reports impact time, incoming
speed, and Earth-centered x/y coordinates. No bounce, landing, or underground
trajectory is displayed. The engine's existing contact tolerance and its
finite-timestep limitations remain unchanged; see milestone 2.4.

The dashed prediction uses numerical trajectory samples for the first initial
analytical period, or the available shorter mission/impact duration. Limiting
this overlay to one revolution keeps coincident dashes legible. It is not an
analytically drawn ellipse. The cyan traveled line uses mission history up to
the current frame. Rendering decimates long polylines to roughly 2,400 points;
this does not remove engine samples or change telemetry/collision calculations.

Apogee and perigee are labeled analytical references from the initial eccentricity
vector and `a(1±e)`. Markers are omitted for near-circular, radial, unbound, and
inside-Earth apsides. Their geography is not a calculated ground location.

At the default zoom, low orbits share a 9,000 km reference radius, so a change
from 400 to 2,000 km moves the satellite while Earth stays the same size.
For paths reaching beyond 8,500 km from Earth's center the reference radius
increases to the largest sampled radius plus 500 km. A cyan ruler at launch
measures the distance from the modeled surface to the spacecraft center when
the view has room. Its solar panels follow the local horizon for readability.

The camera uses one pixels-per-meter factor for x and y, inverting only screen
y. Earth always has radius `EARTH_RADIUS_M` in that transform. The satellite
symbol has a fixed screen size for visibility. Green velocity and amber gravity
arrows show **direction only**; their lengths do not encode magnitude. Magnitudes
are reported in telemetry. The stars and atmospheric rim are purely illustrative.

## Telemetry

Altitude and speed are displayed in km and km/s. Gravity is in m/s², energy
in MJ/kg, and signed specific angular momentum in m²/s. Eccentricity and relative
energy error are dimensionless. All underlying calculations use SI units.
Energy error is relative to the initialized mission's energy. A zero reference
shows N/A. Period is the current osculating bound-ellipse period from
`2*pi*sqrt(a³/mu)`; radial/unbound motion shows N/A. An osculating period may be
shown for a colliding ellipse even though Earth prevents a complete revolution.

These quantities call the existing diagnostics and gravitational acceleration
functions. Switching Earth mode, camera zoom, vectors, or playback multiplier
cannot change the trajectory.

## Earth imagery and offline use

Realistic mode uses a bundled, unmodified NASA Apollo 17 photograph. The black
margin is cropped at rendering time so the image disk corresponds to the model's
Earth radius. Attribution is visible in the view, Settings, and
[`assets/ATTRIBUTION.md`](../src/orbit/gui/assets/ATTRIBUTION.md).

Source: [NASA, The Blue Marble From Apollo 17](https://science.nasa.gov/svs/the-blue-marble-from-apollo-17-101/).
The federal Apollo photograph is public-domain educational imagery; see
[NASA's media-use guidance](https://www.nasa.gov/nasa-brand-center/images-and-media/).
No NASA insignia is used. There is no runtime download or network requirement.
If the cached file cannot load, QPainter draws the procedural Earth automatically.
Technical mode draws an original coarse coastline sketch and an illustrative
latitude/longitude grid. Neither mode models Earth rotation, latitude of the
orbit, a camera ephemeris, or geographic tracking.

## Actual validation results

- Baseline before implementation: **238 passed in 0.74 s**.
- Complete suite after implementation: **301 passed in 6.47 s**.
  This includes the original 238, 52 Qt-independent GUI model tests, and 11 Qt
  widget integration tests.
- Additional 150% Qt scaling run: **11 widget tests passed in 6.19 s**.
- Dependency check: no broken requirements. A distribution wheel built
  successfully and was inspected for the GUI entry point, optional dependency
  metadata, cached Earth image, attribution, and dropdown icon.
- Existing CLI: `Altitude: 800 km`, `Circular speed: 7.456 km/s`,
  `Orbital period: 100.72 minutes`.

Model tests cover unit conversion, all presets, validation, equal coordinate
scaling, inverse transforms, playback rates, pause/restart/step/seek, terminal
clamping, zero-duration contact, between-sample positions, and telemetry.
An engine equality regression compares the entire GUI trajectory result against
`simulate_until_impact`. Interpolated final-impact intervals stay outside Earth.
Widget tests exercise real controls, the background worker, all five presets,
every speed choice, timeline synchronization, all Earth modes including missing
imagery, multiple sizes, and recovery from a calculation failure.

The actual Windows application was launched and inspected. Native interaction
checked all five preset initializations; play, pause, restart, single-step,
timeline navigation, 1000x automatic impact termination, Settings, both Earth
modes, direction vectors, zoom, and camera reset. Every playback speed is also
covered by automated widget/model tests. Both colliding missions stopped at the
first engine-detected surface contact and showed the incoming velocity data.

| Preset at 800 km | Initial speed (km/s) | Minimum sampled altitude (km) | End time (s) | Incoming impact speed (km/s) | Termination |
|---|---:|---:|---:|---:|---|
| Circular, 100% | 7.455539 | 800.000 | 12000.000000 | — | duration_reached |
| Low elliptical, 98% | 7.306428 | 253.695 | 12000.000000 | — | duration_reached |
| High elliptical, 110% | 8.201093 | 800.000 | 12000.000000 | — | duration_reached |
| Earth impact, 95% | 7.082762 | 0.000 | 1609.279789 | 8.007810 | earth_impact |
| Radial free fall, 0% | 0.000000 | 0.000 | 445.734580 | 3.736245 | earth_impact |

All use dt=1 s. GUI speed inputs retain nine decimal places in km/s; rounding
at that input boundary can cause tiny differences from the full-precision
milestone 2.4 experiments. Minimum altitude here is the minimum stored sample,
not an independently refined altitude extremum. Reproducible machine-readable
results are in [`gui_preset_validation.csv`](../experiments/results/gui_preset_validation.csv).
Initialization wall times include the GUI worker/notification path and vary
with machine load; they are not universal performance claims.

## Screenshots and visual review

Native desktop captures of the running application:

![Realistic Earth, native Windows desktop](screenshots/orbit-realistic-desktop.jpg)
![Technical Earth, native Windows desktop](screenshots/orbit-technical-desktop.jpg)

Reproducible offscreen widget captures (not substituted for the native checks):

- [1920×1080 realistic](screenshots/orbit-realistic-1920.png)
- [1920×1080 technical](screenshots/orbit-technical-1920.png)
- [2560×1440 technical](screenshots/orbit-technical-2560.png)
- [1366×768 laptop](screenshots/orbit-laptop-1366.png)
- [1080×680 compact](screenshots/orbit-compact-1080.png)
- [Missing-image procedural fallback](screenshots/orbit-offline-fallback.png)

Inspection covered clipping, text overlap, Earth aspect ratio, telemetry units,
marker positioning, and hierarchy. Fixes included keeping the initialization
action visible below the scroll area, moving left-side apsis labels outward,
avoiding overlapping multi-revolution prediction dashes, and packaging a small
PNG dropdown icon so SVG image-plugin availability is not required. The offscreen
Windows harness explicitly loads installed system fonts; it does not bundle them.

To reproduce the captures and preset table:

```powershell
.\.venv\Scripts\python.exe experiments/gui_validation.py
```

## Files and remaining limitations

New GUI modules: `gui/model.py` (no Qt dependency), `gui/window.py` (widgets and
worker), `gui/view.py` (QPainter rendering), `gui/theme.py` (styling), and the
package/launch entry points. Assets include NASA imagery/credit and the original
dropdown icon. New tests are `test_gui_model.py` and `test_gui_widgets.py`.
The QA script, preset CSV, screenshots, this document, README, and the optional
dependency/package-data entries in `pyproject.toml` complete the milestone.

The simplified spherical Earth, vacuum, fixed-timestep numerical limitations
remain. Use smaller physics steps for greater accuracy; a fast playback setting
does not increase integration error. The GUI precomputes a bounded mission;
it does not support indefinite propagation or cancellation halfway through a
calculation. Close requests during calculation complete afterward. Configured
limits cap the history at approximately 120,001 states.

Geographic outlines are deliberately coarse, and the photo is static. Vector
arrows and spacecraft size are symbolic. High-speed unbound trajectories can
make Earth small when fitting the entire mission; camera zoom is available.
The target rendering rate is approximately 60 FPS, not a guaranteed or measured
hardware frame rate. Native cross-monitor DPI transitions and other operating
systems were not tested. Physical Windows display settings were not changed;
150% scaling was exercised in a separate Qt test process. Small displays require
sidebar scrolling, and windows smaller than 1080×680 logical pixels are outside
this milestone's supported layout. No 3D, AI, accounts, subsystem failures,
or unrelated features were introduced.
