# ORBIT

A beginner-friendly Python satellite mission simulator. Milestone 1 calculates
circular speed and orbital period; it does not yet propagate a trajectory.
No API keys or paid services are needed.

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
3. Implement `src/orbit/exercises.py` yourself.
4. Run `.\.venv\Scripts\python.exe -m pytest exercise_tests -q`.
   Those tests intentionally fail until you finish the exercises.

`tests/` checks the completed module; `exercise_tests/` checks your work and
is excluded from the default test run. Neither skips nor expected-failure
markers hide unfinished exercise implementations.

Next milestones: 2D gravity vectors, a time integrator with energy checks,
orbit plotting, then mission maneuvers. Learn and test each before adding UI.
