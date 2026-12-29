# ORBIT validation

A fresh Windows environment with Python 3.13.14, PySide6 6.12.1 and pytest
9.2.0 passed **344 tests**. This includes the worked examples and the offscreen
desktop tests. Without the GUI extra, pytest skips the Qt widget module.

## Reproduce the checks

From the repository root with the [desktop environment](README.md) activated,
run these commands. The GUI check refreshes the eight captures under
`docs/screenshots/refined/` and the CSV under `experiments/results/`.
The conservation study writes to a separate directory so you can compare
results without replacing the checked-in data.

```powershell
python -m pip check
python -m pytest -q
python -m orbit
python experiments/gui_validation.py
python experiments/earth_impact.py
python experiments/verlet_accuracy.py
python experiments/conservation_analysis.py --output-dir build/reproduction --repeats 1
```

## Results

| Check | Result |
|---|---|
| Command-line demo | At 400 km, circular speed was 7.673 km/s and the period was 92.41 minutes. |
| Mission control | Three orbital presets reached 12,000 s. Earth Impact stopped at 1,609.280 s and Radial Free Fall at 445.735 s. Each final frame matched the engine state. |
| Camera and inputs | The 400, 800 and 2,000 km launches shared one scale. Tests covered edits before impact, changes during recalculation, pausing and closing. |
| Impact study | All eight outcomes agreed with the analytical model. With a 1 s step, the largest impact-time difference was about 0.0032 s. |
| Circular orbit at 800 km | Reducing the step from 60 s to 1 s reduced the position error after one analytical revolution from about 58.5 km to 16.2 m. |
| Ten-orbit conservation study | All 20 comparison rows and 200 per-orbit rows reproduced the saved numerical results within floating-point tolerance. Machine timings and repeat counts were excluded. |

These results cover a planar, spherical Earth in vacuum. Integration error
depends on the timestep, especially near a grazing impact. The desktop checks
use Qt's offscreen platform and do not test every monitor or operating system.
See [impact detection](docs/MILESTONE_2_4.md), [conservation](docs/MILESTONE_2_5.md)
and [mission control](docs/MILESTONE_2_6.md) for the methods and earlier runs.
