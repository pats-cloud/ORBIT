# Milestone 2.5: Conservation analysis

This milestone adds reusable diagnostics, analytical validation, and a
twenty-case conservation experiment. Existing source and tests are preserved.
It introduces no visualization, dashboard, or additional runtime dependency.

## Reusable API

`src/orbit/diagnostics.py` provides these functions:

| Function | Result |
| --- | --- |
| `specific_kinetic_energy(state)` | Kinetic energy per mass, J/kg |
| `specific_potential_energy(state)` | Gravitational potential energy per mass, J/kg |
| `total_specific_energy(state)` | Total mechanical energy per mass, J/kg |
| `specific_angular_momentum(state)` | Signed out-of-plane angular momentum per mass, m^2/s |
| `absolute_conservation_error(value, reference)` | Nonnegative difference, in the input's units |
| `relative_conservation_error(value, reference)` | Dimensionless error fraction, or `None` |
| `orbital_eccentricity(state)` | Dimensionless eccentricity |
| `semi_major_axis(state)` | Bound, nondegenerate ellipse size in meters, or `None` |
| `estimate_orbital_period(samples)` | Observed median revolution time in seconds, or `None` |
| `summarize_diagnostics(samples)` | Immutable `DiagnosticsSummary` |

```python
from orbit.diagnostics import summarize_diagnostics
from orbit.integrator import simulate
from orbit.state import circular_state

history = simulate(circular_state(800_000), duration=20_000, dt=5)
summary = summarize_diagnostics(history)
print(summary.max_relative_energy_error)
print(summary.estimated_orbital_period)
```

The summary also accepts `SimulationResult.states` from collision simulations,
or a generator of timestamped states. It reports sample count and duration;
initial/final energy and angular momentum; maximum absolute/relative errors
for both invariants; minimum/maximum altitude and speed; and an observed period.
Extrema are sampled extrema, not an interpolated continuous trajectory's extrema.

## Equations and physical assumptions

Earth's existing mu and radius constants are reused. Position r=(x,y) is
Earth-centered in meters, velocity v=(vx,vy) in m/s, and time in seconds.
The model is a spherical, fixed Earth, a negligible satellite mass, and no
drag, thrust, or other gravitational bodies. Potential is zero at infinity.

```text
r = hypot(x, y)
K = (vx^2 + vy^2)/2
U = -mu/r
epsilon = K + U
h_z = x*vy - y*vx
```

These are specific quantities: the satellite mass has been divided out. Thus
energy is in J/kg (equivalently m^2/s^2), and h_z is in m^2/s. Positive h_z means
counterclockwise motion; clockwise motion has negative h_z. Signed momentum
allows a direction reversal to register as a conservation error.

For an invariant C and its initial reference C0:

```text
absolute error = abs(C - C0)
relative error = abs(C - C0)/abs(C0)
signed relative energy error = (epsilon - epsilon0)/abs(epsilon0)
```

The reusable error functions return nonnegative errors. The experiment also
records signed energy errors, because absolute values hide the shape of an
oscillation. All relative errors are fractions, not percentages.

Eccentricity is computed from the eccentricity vector:

```text
e_x = vy*h_z/mu - x/r
e_y = -vx*h_z/mu - y/r
e = hypot(e_x, e_y)
```

This is the planar form of `e_vector = (v cross h)/mu - r_vector/r`, described
in [the state-vector orbital-elements reference](https://orbital-mechanics.space/classical-orbital-elements/orbital-elements-and-the-state-vector/).
Using the vector avoids subtracting nearly equal quantities under a square
root when e is close to zero. Circles have e=0, ordinary bound ellipses e<1,
parabolic motion e=1, and hyperbolic motion e>1. Purely radial motion also has
e=1 and must be distinguished by its zero angular momentum and energy.

For a nondegenerate bound orbit:

```text
a = -mu/(2*epsilon)
T = 2*pi*sqrt(a^3/mu)
```

The implementation returns `None` for the axis of radial, unbound, or
numerically marginal states. Near escape, kinetic and potential energies
nearly cancel. If energy is not more negative than 16 floating-point spacings
on the larger of their scales, its sign is treated as marginal. This deliberately
avoids reporting an unreliable enormous ellipse; it also excludes extremely
weakly bound states that cannot be classified robustly at this precision.

## Validation and zero denominators

An exact zero reference makes relative error undefined, including 0/0, so the
relative-error API and summary return `None`. Absolute error remains available.
A tiny but nonzero reference can produce a large relative error; no arbitrary
epsilon is substituted into the denominator. Nonfinite computed results raise
`ValueError` instead of silently emitting NaN or infinity.

States must be `SatelliteState` objects with a finite, positive radius. Histories
must be nonempty with finite, nonnegative, strictly increasing timestamps.
A single sample is valid and has zero duration. Scalar error inputs accept
finite Python integers/floats, excluding booleans. Unsupported types raise
`TypeError`; invalid numbers or time ordering raise `ValueError`.

## Observed period estimation

The summary's period is measured from the supplied positions rather than copied
from the analytical formula. Position angles from `atan2(y,x)` are unwrapped
in the direction of initial angular momentum. Each accumulated 2*pi marks a
return to the initial radial direction. Crossing times are linearly interpolated
between adjacent samples, and the median full-revolution interval is returned.

`None` means there is no complete revolution, the initial orbit is non-elliptical,
or an angular reversal/ambiguous half-turn is detected. Angular advance must
be less than pi between samples; coarse sampling can alias complete turns,
which no position-only estimator can reconstruct. The estimate is a numerical
revolution period, not necessarily a perigee-to-perigee period for a numerically
precessing ellipse. Impact-truncated histories usually have no period estimate.

## Independent analytical expectations

All starts have r0=7,171,000 m, zero radial velocity, and tangential velocity
v0=f*sqrt(mu/r0). The reference calculations use f directly, independently of
the diagnostics functions that recover invariants and elements from a state:

```text
epsilon0 = (mu/r0)*(f^2/2 - 1)
h0 = r0*f*sqrt(mu/r0)
a = r0/(2 - f^2)
e = abs(1 - f^2)
rp = a*(1-e); ra = a*(1+e)
T = 2*pi*sqrt(a^3/mu)
minimum speed = h0/ra; maximum speed = h0/rp
```

For f<1 the initial position is apogee; for 1<f<sqrt(2) it is perigee. All five
chosen orbits are bound and have perigees above Earth. This study therefore
uses the existing `simulate()` function, with no impacts or event projection.
After exactly 10*T, each ideal trajectory returns to its initial position.

| Fraction | Eccentricity | Individual period (s) | Analytical minimum altitude (m) | Analytical maximum altitude (m) |
| ---: | ---: | ---: | ---: | ---: |
| 98% | 0.0396 | 5701.395361 | 253690.650250 | 800000.000000 |
| 99% | 0.0199 | 5867.379465 | 520162.957153 | 800000.000000 |
| 100% | 0 | 6043.389202 | 800000.000000 | 800000.000000 |
| 105% | 0.1025 | 7107.696554 | 800000.000000 | 2437944.289694 |
| 110% | 0.2100 | 8606.764647 | 800000.000000 | 4612430.379747 |

The state-derived initial energies agree with the independent references to
within 7.46e-9 J/kg. The CSV also includes both calculated initial eccentricities
and axes, analytical speed ranges, and observed periods for direct comparison.

## Experimental methodology and CSV exports

Run from the repository root with the editable installation:

```powershell
.\.venv\Scripts\python.exe experiments\conservation_analysis.py
```

The standard-library script runs five fractions times four timesteps (1, 5,
10, and 30 s), each for ten of that orbit's own analytical periods. A shortened
final step lands exactly at 10*T. All returned samples are used for diagnostics.
No single shared circular period is used for the elliptical runs.

For timing, each case has one untimed warm-up followed by three simulations.
`perf_counter` measures integration and sample storage; the median is reported.
Old sample cleanup, diagnostics, startup, and CSV writing are outside the timed
region. The reported execution time is therefore not the whole experiment's
runtime. Timing varies with machine load and is not bit-for-bit reproducible.
`--repeats N` changes the repeat count; `--output-dir PATH` changes the destination.

Outputs (intentional experiment artifacts, not temporary files):

- `experiments/results/conservation_analysis.csv`: 20 comparison rows, full
  precision, with unit-bearing column names, analytical references, summary
  diagnostics, final position error, steps, duration, timing, and energy trends.
- `experiments/results/conservation_energy_by_orbit.csv`: 200 rows with signed
  energy-error minima, maxima, spans, and endpoint values for each orbit.

The files are regenerated on each run. Mathematical results should reproduce
within floating-point differences on compatible runtimes; timings will vary.

## Measured comparison

Recorded with Python 3.13.14. Energy and angular-momentum columns are maximum
relative errors against the initial numerical state. Altitudes and position
errors are in meters; execution time is the median defined above.

| Fraction | dt (s) | e | T (s) | Max relative energy error | Max relative h error | Min altitude (m) | Max altitude (m) | Final position error (m) | Time (s) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 98% | 1 | 0.0396 | 5701.395361 | 4.859908e-8 | 1.456147e-14 | 253694.555 | 800000.000 | 166.226 | 0.115918 |
| 98% | 5 | 0.0396 | 5701.395361 | 1.214722e-6 | 6.698277e-15 | 253788.254 | 800000.000 | 4155.644 | 0.022011 |
| 98% | 10 | 0.0396 | 5701.395361 | 4.855713e-6 | 4.950900e-15 | 254081.130 | 800000.000 | 16622.019 | 0.010824 |
| 98% | 30 | 0.0396 | 5701.395361 | 4.339708e-5 | 3.494753e-15 | 257203.276 | 800000.000 | 149528.080 | 0.003552 |
| 99% | 1 | 0.0199 | 5867.379465 | 2.288046e-8 | 1.585582e-14 | 520166.840 | 800000.000 | 163.724 | 0.117635 |
| 99% | 5 | 0.0199 | 5867.379465 | 5.718004e-7 | 1.210808e-14 | 520260.032 | 800000.000 | 4093.097 | 0.022930 |
| 99% | 10 | 0.0199 | 5867.379465 | 2.284571e-6 | 1.138736e-14 | 520551.255 | 800000.000 | 16371.961 | 0.011164 |
| 99% | 30 | 0.0199 | 5867.379465 | 2.030904e-5 | 3.459452e-15 | 523656.515 | 800000.000 | 147290.242 | 0.003645 |
| 100% | 1 | 0 | 6043.389202 | 3.216943e-13 | 1.526916e-14 | 800000.000 | 800003.876 | 162.344 | 0.116427 |
| 100% | 5 | 0 | 6043.389202 | 1.825555e-10 | 5.708097e-15 | 800000.000 | 800096.891 | 4058.616 | 0.023058 |
| 100% | 10 | 0 | 6043.389202 | 2.920562e-9 | 3.282156e-15 | 799999.999 | 800387.558 | 16234.197 | 0.011435 |
| 100% | 30 | 0 | 6043.389202 | 2.362593e-7 | 2.854048e-15 | 799999.880 | 803487.268 | 146066.424 | 0.003825 |
| 105% | 1 | 0.1025 | 7107.696554 | 8.589938e-8 | 1.916290e-14 | 800000.000 | 2437948.359 | 173.629 | 0.140776 |
| 105% | 5 | 0.1025 | 7107.696554 | 2.147563e-6 | 1.032894e-14 | 800000.000 | 2438046.016 | 4340.789 | 0.027795 |
| 105% | 10 | 0.1025 | 7107.696554 | 8.591243e-6 | 6.795353e-15 | 800000.000 | 2438351.171 | 17363.496 | 0.013589 |
| 105% | 30 | 0.1025 | 7107.696554 | 7.741604e-5 | 4.892654e-15 | 800000.000 | 2441605.526 | 156279.440 | 0.004512 |
| 110% | 1 | 0.2100 | 8606.764647 | 1.498952e-7 | 3.528642e-14 | 800000.000 | 4612435.123 | 224.144 | 0.171461 |
| 110% | 5 | 0.2100 | 8606.764647 | 3.747430e-6 | 6.097285e-15 | 800000.000 | 4612548.941 | 5603.721 | 0.033358 |
| 110% | 10 | 0.2100 | 8606.764647 | 1.499034e-5 | 6.227014e-15 | 800000.000 | 4612904.633 | 22415.719 | 0.016507 |
| 110% | 30 | 0.2100 | 8606.764647 | 1.349724e-4 | 4.151343e-15 | 800000.000 | 4616699.760 | 201799.365 | 0.005461 |

At dt=1 s, altitude-extreme errors against analytical predictions are about
3.88-4.74 m. At dt=30 s they reach 3.49-4.27 km. The observed revolution periods
are approximately 0.00218-0.00273 s longer than analytical periods at dt=1 s,
and 1.96-2.46 s longer at dt=30 s. Final return-position errors grow from
162-224 m to 146-202 km across the same timestep range.

For noncircular orbits, energy and position errors approximately follow the
expected second-order dt^2 scaling. The circular energy diagnostic has more
favorable cancellation, approaching dt^4 until roundoff becomes important;
this does not change the order of the integrator itself.

## Do energy errors oscillate or accumulate?

The investigation retains signed errors, divides each history into ten bins of
one analytical period, and measures each bin's peak-to-peak range. Values at
exact period boundaries are linearly interpolated from energy samples. A
least-squares slope is fitted to errors at 0, T, ..., 10*T and exported as
`energy_endpoint_slope_per_orbit`. This diagnostic is not a proof of secular
drift: numerical phase lag and boundary interpolation can also create a trend.

The evidence is dominated by repeated oscillation, not steadily growing energy
error over these ten orbits. Subcircular starts mainly oscillate below initial
energy; supercircular starts mainly above it. An oscillation need not cross zero.
The first and last orbit energy spans differ by less than 0.016% in every case.

At the largest requested timestep:

| Fraction | First-orbit energy span | Last/first span | Final signed relative energy error | Endpoint slope per orbit |
| ---: | ---: | ---: | ---: | ---: |
| 98% | 4.339708e-5 | 0.999880 | -2.132053e-9 | -2.101298e-10 |
| 99% | 2.030878e-5 | 0.999968 | -1.446758e-9 | -6.033413e-11 |
| 100% | 2.362552e-7 | 1.000006 | +1.601689e-11 | +4.690304e-13 |
| 105% | 7.741505e-5 | 0.999937 | +1.028612e-8 | +1.005865e-9 |
| 110% | 1.349721e-4 | 0.999840 | +6.216583e-8 | +4.147156e-9 |

Small nonzero trends remain. For example, the 110%, 30 s run ends at a signed
relative energy error of 6.22e-8, only about 0.046% of its 1.35e-4 oscillation
span. It would be incorrect to label this exactly zero drift or extrapolate
the ten-orbit fit indefinitely. In the one-second circular run, the energy
oscillation is so small that roundoff affects these comparisons appreciably.

This behavior is consistent with the favorable energy behavior of symplectic
methods at fixed small step sizes; see [Gauckler, Hairer, and Lubich's overview](https://www.unige.ch/~hairer/preprints/icm.pdf).
The final partial step and floating-point arithmetic mean this implementation
does not use a perfectly fixed step sequence throughout, nor conserve physical
energy exactly.

Angular momentum stays much closer to constant: the largest relative error
across all runs is 3.53e-14. Central-force kicks apply acceleration parallel to
position, so they add no torque; straight drifts preserve the cross product
as well. Verlet combines these operations, conserving angular momentum in
exact arithmetic. Small measured changes are consistent with rounding.

Conserved quantities alone do not determine position along an orbit. The
satellite can retain nearly the right energy and angular momentum while its
phase and ellipse orientation gradually deviate. The return-position errors
show why conservation diagnostics complement, rather than replace, trajectory
accuracy checks.

## Tests, verification, and limits

Before implementation: **170 core tests passed in 0.69 s**.
After implementation: **238 core tests passed in 0.75 s**, including 68 new cases.

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

Tests cover hand-calculated SI energies and signed momentum; independent
eccentricity/axis references; matching perigee/apogee invariants; clockwise,
radial, parabolic, hyperbolic, and near-escape states; zero references; sampled
extrema and interior errors; circular and elliptical period estimates; short,
ambiguous, reversed, and collision-truncated histories; nonuniform timestamps;
generators; immutability; multiple-orbit conservation; and invalid/overflowing
inputs. The separate intentionally unfinished exercise suite is unchanged.

CSV checks confirmed 20 cases, 200 per-orbit rows, exactly ten individual
analytical periods per run, finite metrics, and no Earth intersections.
The experiment establishes behavior for these initial conditions and ten
periods, not arbitrary eccentricity or duration. Sampling and phase
interpolation affect extrema and observed periods. Very small timesteps
increase cost and rounding opportunities; very large timesteps can produce
inaccurate trajectories despite small invariant errors.
