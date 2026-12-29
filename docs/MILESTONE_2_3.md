# Milestone 2.3: Velocity Verlet integration

This milestone advances a satellite's position and velocity under the existing
two-dimensional gravity model. It adds `orbit.integrator`, its core tests, and
a reproducible numerical experiment. Existing source files are unchanged.

## API and units

```python
from orbit.integrator import simulate, velocity_verlet_step
from orbit.physics import orbital_period
from orbit.state import circular_state

initial = circular_state(800_000)  # altitude in meters
after_ten_seconds = velocity_verlet_step(initial, dt=10)
samples = simulate(initial, duration=orbital_period(initial.radius()), dt=10)
final_time, final_state = samples[-1]
```

`velocity_verlet_step(state, dt)` returns a new frozen `SatelliteState` and
never changes `state`. Position is in meters, velocity in m/s, acceleration
in m/s^2, and `dt` in seconds. It reuses `gravitational_acceleration` and the
existing physical constants through that function.

`simulate(initial_state, duration, dt)` returns a list of `(time, state)`
tuples, beginning with `(0.0, initial_state)` and ending at exactly `duration`.
The first state may be shared safely because it is immutable; each subsequent
state is a new object. Zero duration returns only the initial sample.

Times accept Python integers and floats. Booleans and unsupported types raise
`TypeError`. A nonfinite, negative, or zero timestep raises `ValueError`;
duration may be zero but must otherwise be finite and positive. Integers too
large for a finite float are also rejected. Existing gravity/state validation
rejects singular or nonfinite step results.

All samples are retained, so memory and work grow approximately as duration/dt.
The caller should choose a reasonable duration and timestep for the machine.

## The step equations

Let r = (x, y), v = (vx, vy), and a(r) be gravitational acceleration. First
calculate a_old = a(r_old), then apply these equations component by component:

```text
r_new = r_old + v_old * dt + 0.5 * a_old * dt^2
a_new = a(r_new)
v_new = v_old + 0.5 * (a_old + a_new) * dt
```

For position, the displacement combines velocity times time with the familiar
one-half acceleration times time squared. Gravity changes as position changes,
so velocity uses the average of the acceleration at the two endpoints.

The position equation is a Taylor approximation to position as a function of
time. The velocity equation approximates the integral of acceleration with a
trapezoid. Together they form a second-order method: over a fixed smooth
trajectory, the leading accumulated position/velocity error scales as dt^2.
Halving dt therefore generally reduces that error by approximately four.

## Duration and the final partial step

Simulation target times use step_number * dt rather than repeatedly adding dt.
For duration=25 and dt=10, the samples are at 0, 10, 20, and 25 seconds. The final
state is computed using a five-second step; only relabeling a ten-second step
would give the wrong physical state.

Decimal fractions are not always exact binary floating-point numbers. For
example, 3 * 0.3 is slightly below 0.9. A remainder no larger than one floating-
point spacing (`math.ulp`) is absorbed into the final step, provided it is no
more than half a nominal step. This avoids a spurious nearly zero-length step
without discarding a substantial final interval. Every step uses the actual
difference between its two timestamps. A clock that cannot advance raises an
error instead of silently looping.

## Reproduce the experiment

From the repository root, using the existing editable installation:

```powershell
.\.venv\Scripts\python.exe experiments\verlet_accuracy.py
```

The starting altitude is 800,000 m, with circular speed from `circular_state`.
The theoretical orbital period is computed by the existing `orbital_period`:

```text
T = 6043.389201686044 seconds = 100.723153361 minutes
Initial specific orbital energy = -27792528.364244875 J/kg
```

Each run ends at exactly this same period, including its partial final step.
For the exact circular solution, the satellite returns to its initial position
at T. Metrics are defined as follows:

- Maximum altitude deviation: max(abs(altitude(t) - 800000)), in meters.
- Final position error: hypot(x(T) - x(0), y(T) - y(0)), in meters.
- Specific orbital energy: epsilon = (vx^2 + vy^2)/2 - mu/r, in J/kg.
- Maximum relative energy error: max(abs(epsilon(t) - epsilon(0)) / abs(epsilon(0))).
- Integration steps: number of returned samples minus the initial sample.
- Runtime: median of five runs after an untimed warm-up for each timestep.
  `perf_counter` measures simulation and sample storage, excluding metric
  calculations, output formatting, and Python startup.

Both maxima are taken over the returned samples, not all intermediate points
of a continuous trajectory. Relative energy errors are fractions, not percent.

Measured locally on 2026-12-23 with Python 3.13.14:

| dt (s) | Max altitude deviation (m) | Final position error (m) | Max relative energy error | Steps | Median runtime (ms) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 60 | 13937.043344 | 58457.867174 | 3.763187118e-6 | 101 | 0.183000 |
| 30 | 3487.207248 | 14618.536180 | 2.362552191e-7 | 202 | 0.368600 |
| 10 | 387.557596 | 1623.778673 | 2.920560543e-9 | 605 | 1.106000 |
| 5 | 96.891364 | 405.917990 | 1.825554581e-10 | 1209 | 2.233800 |
| 1 | 3.875683 | 16.234863 | 2.934119687e-13 | 6044 | 11.458900 |

These are actual measured runtimes, not performance guarantees; machine load,
allocation, and timer resolution affect such short runs.

## Interpreting the results

Reducing dt from 60 to 30 seconds divides both altitude and final-position
errors by almost four. The 10-to-5-second comparison shows the same behavior,
consistent with second-order convergence. At one second the maximum sampled
altitude deviation is about 3.876 m and the final position error about 16.235 m.
More, smaller steps follow the curved trajectory more closely, at increased
execution time and memory cost.

Energy error decreases even faster here: approximately sixteenfold when dt is
halved. This is a favorable property of this initially circular orbit and this
energy diagnostic, not evidence that Velocity Verlet is fourth-order in
general. For conservative forces and a fixed timestep, the method has good
long-term energy behavior, but it does not conserve the exact physical energy
at every sample. A small energy error also does not guarantee a small orbital
phase error, as the final position column illustrates.

Eventually floating-point roundoff limits improvement, so arbitrarily smaller
steps do not guarantee arbitrarily smaller errors. This experiment checks one
circular orbit; it does not establish accuracy for every eccentric orbit or
every duration. There is no visualization, collision detection, dashboard, or
new force model in this milestone.

## Validation

Before implementation: 70 core tests passed in 0.06 s.
After implementation: 110 core tests passed in 0.08 s, including 40 new cases.

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

New tests cover hand-calculated position and velocity updates, both gravity
evaluations, actual gravitational motion, immutable inputs and outputs,
invalid time/state inputs, singular and nonfinite results, timestamp ordering,
zero duration, exact and fractional final intervals, circular-orbit stability,
energy error, and second-order timestep convergence. The intentionally
unfinished `exercise_tests` directory is outside this core suite.
