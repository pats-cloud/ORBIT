# Milestone 2.4: Earth collision detection

Implemented on `feature/orbital-engine`, without changing existing source or
tests. The model remains a spherical Earth with its existing radius and
gravitational parameter, no atmospheric drag, and no Earth rotation.

## Files and compatibility

- `src/orbit/collision.py`: continuous step contact search and a simulation
  function that stops at contact.
- `tests/test_collision.py`: 60 new core test cases.
- `experiments/earth_impact.py`: the eight requested launches and independent
  analytical comparisons.

`velocity_verlet_step()` and `simulate()` retain their original behavior and
return types. The old simulation deliberately does not stop at Earth. Call
the new function when impact termination is wanted:

```python
from orbit.collision import simulate_until_impact
from orbit.state import SatelliteState, circular_state

circular = circular_state(800_000)
initial = SatelliteState(circular.x, 0, 0, 0.95 * circular.vy)
result = simulate_until_impact(initial, duration=12_000, dt=1)
print(result.termination_reason)
print(result.impact_time, result.impact_position, result.impact_velocity)
```

All quantities use SI units: seconds, meters, and meters per second.

## Result and initial-condition contracts

`SimulationResult` is a frozen dataclass containing:

| Field | Meaning |
| --- | --- |
| `states` | Immutable tuple of `(elapsed_seconds, SatelliteState)` samples |
| `termination_reason` | `duration_reached`, `earth_impact`, or `initial_below_surface` |
| `impact_time` | Elapsed seconds at contact, or `None` |
| `impact_position` | `(x, y)` in meters, or `None` |
| `impact_velocity` | Incoming `(vx, vy)` in m/s, or `None` |

The history includes the original state at zero and the final state. A contact
ends the simulation immediately, includes the refined contact sample, and
produces no post-impact states. Velocity is the incoming velocity; the model
does not set it to zero, bounce, or simulate penetration.

An initial position on the surface is contact at time zero, regardless of
velocity direction. An initially buried state terminates at time zero with
`initial_below_surface`. Its actual initial position and velocity are preserved;
the metadata describes an overlap, not a reconstructed earlier surface crossing.
These initial conditions take precedence over zero duration. Above Earth, zero
duration returns only the initial sample with `duration_reached`.

`duration` must be finite and nonnegative. `dt` and `time_tolerance` must be
finite and positive. Ordinary integers and floats are accepted, but booleans,
strings, and other unsupported types raise `TypeError`. Invalid numeric inputs
raise `ValueError`. State type and finite radius are checked before simulation.
An unrepresentable swept path raises an error rather than silently missing a
collision. All time arguments are validated even for immediate termination.

## Why checking endpoints is insufficient

A fast satellite can enter Earth and exit it within one timestep. Both endpoint
altitudes would then be positive. Even a straight line between the endpoints
is insufficient: the numerical trajectory is curved, so that line can either
miss an actual crossing of the curve or falsely cross Earth when the curve does
not. The tests include both situations, as well as narrow contacts far from the
step midpoint.

The new detector searches the complete quadratic position path implied by the
Velocity Verlet position update, before attempting the full endpoint update:

```text
r(t) = r0 + v0*t + 0.5*a0*t^2,    0 <= t <= dt
```

This also detects an earlier impact if the proposed endpoint would be Earth's
center, where evaluating gravity would be singular.

## First-contact refinement method

Let `u=t/dt`, and scale positions by Earth radius R. Then

```text
p(u) = p + b*u + c*u^2
p = r0/R; b = v0*dt/R; c = 0.5*a0*dt^2/R
```

Contact occurs when `|p(u)|=1`. Squared radius is a fourth-degree polynomial.
Its derivative is cubic:

```text
d(|p(u)|^2)/du = d0 + d1*u + d2*u^2 + d3*u^3
d0 = 2*(p dot b)
d1 = 2*(b dot b + 2*p dot c)
d2 = 6*(b dot c)
d3 = 4*(c dot c)
```

For vectors `(x1,y1)` and `(x2,y2)`, their dot product means `x1*x2+y1*y2`.
The derivative is zero at radial turning points. Finding these points divides
the step into intervals on which radius increases or decreases monotonically.
This is the calculus idea that a continuous derivative cannot change sign
without passing through zero.

The implementation finds the cubic roots by finding its derivative roots,
partitioning into monotone intervals, and bisecting sign changes. That recursive
process stops at a linear equation. Near-zero polynomial values at turning
points also capture repeated roots. Coefficients are normalized before root
evaluation; Horner's rule evaluates polynomials by nested multiplication.
Sign comparisons avoid multiplying tiny numbers that might underflow.

The radial intervals are examined in chronological order. The first interval
that reaches Earth is bisected using the geometric height `hypot(x,y)-R`.
The returned time is the midpoint of the final bracket. Bisection stops when
its width is at most `time_tolerance` (default 1e-6 s), or when floating-point
endpoints cannot be separated further. A grazing turning point needs no sign
change and is also detected.

After finding contact time, the position is projected radially onto the sphere
to avoid reporting a slightly buried state due to finite time resolution. Its
velocity uses the same partial-step average-acceleration rule as Verlet:

```text
v_contact = v0 + 0.5*(a0 + gravity(r_contact))*t_contact
```

`find_earth_impact(state, dt, time_tolerance=...)` exposes this one-step search,
returning `(elapsed_time, contact_state)` or `None`.

## Accuracy and limitations

There are separate sources of error:

1. **Integration error:** the quadratic step is an approximation to the actual
   gravitational trajectory. Reducing dt improves the underlying path; refining
   an event on a large, inaccurate step cannot repair that path. Detection
   covers the numerical step curve, not every possible true trajectory hidden
   by an arbitrarily large timestep. No adaptive integration is introduced.
2. **Event localization:** for an ordinary crossing and a correctly resolved
   bracket, midpoint error relative to the numerical path is at most half the
   final bracket width. This is not a bound on error relative to the true orbit.
   Spatial uncertainty is approximately speed times time uncertainty before
   the surface projection. At 8 km/s and a 1e-6 s bracket this is millimeters.
3. **Floating-point and grazing ambiguity:** radial turning points are resolved
   numerically, not symbolically. A grazing minimum or endpoint within 1e-6 m
   of the surface is treated as contact. Near-multiple roots and extremely
   ill-conditioned inputs are limited by floating-point precision. The
   micrometer band can classify an extremely close miss as contact. Surface
   projection itself can leave nanometer-scale roundoff in the stored radius.

For the requested one-second experiment, the largest actual impact-time error
is about 0.003175 s, much larger than the 1e-6 s event tolerance. This illustrates
the distinction between refining an event and improving the physical orbit.
The radial-fall convergence test verifies improvement when dt is halved.

## Analytical predictions

For these starts, r0 = 7,171,000 m and v0 = f*sqrt(mu/r0), where f is the chosen
fraction of circular speed. Initial radial velocity is zero. For 0 < f < 1,
the satellite begins at the ellipse's apogee. Conservation of specific energy
and angular momentum gives:

```text
epsilon = v0^2/2 - mu/r0
h = r0*v0
a = r0/(2 - f^2)
e = 1 - f^2
rp = a*(1-e) = r0*f^2/(2 - f^2)
```

Here a is semimajor axis, e eccentricity, and rp perigee radius. Contact occurs
if rp <= R. Solving rp=R gives the surface-grazing threshold:

```text
f_critical = sqrt(2*R/(r0+R)) = 0.97001264481
```

Thus the 99% and 98% starts are elliptical but remain above the surface; the
95% and slower cases intersect Earth. The 100% case remains circular.
Perigees below Earth are mathematical predictions from the untruncated
point-mass orbit; the simulation terminates at the surface instead.

For an impacting ellipse, use the inbound eccentric anomaly E:

```text
R = a*(1 - e*cos(E))
E = 2*pi - acos((1-R/a)/e)
n = sqrt(mu/a^3)
t_impact = (E - e*sin(E) - pi)/n
```

The subtraction of pi accounts for starting at apogee. The mean-anomaly
relation `M=E-e*sin(E)` and its connection to elapsed time are described in
[Bryan Weber's derivation of Kepler's equation](https://orbital-mechanics.space/time-since-periapsis-and-keplers-equation/elliptical-orbits/).
The geometric perigee and ellipse relations are also summarized in
[his elliptical-orbit reference](https://orbital-mechanics.space/the-orbit-equation/elliptical-orbits/).

The 0% case has zero angular momentum. It is radial fall, handled separately
rather than interpreting it as an ordinary e=1 parabolic orbit. Integrating
the energy equation for fall from rest gives, with q=R/r0:

```text
t_radial = sqrt(r0^3/(2*mu)) * (acos(sqrt(q)) + sqrt(q*(1-q)))
```

Energy conservation predicts impact speed for all impacting cases:

```text
v_impact = sqrt(v0^2 + 2*mu*(1/R - 1/r0))
```

## Experiment: 800 km, dt=1 s, up to 12,000 s

Measured locally on 2026-12-23 with Python 3.13.14. Circular speed is
7455.538661189 m/s. Time is measured from release. Minimum altitude is the
minimum over returned states, including the refined impact state. It is a
sampled minimum for surviving orbits; between-sample minima can be slightly
lower. Nanometer-scale surface-projection roundoff is displayed as zero.

| Circular speed fraction | Initial speed (m/s) | Minimum altitude (m) | Impact? | Time to impact (s) | Impact speed (m/s) | Termination reason |
| ---: | ---: | ---: | :---: | ---: | ---: | --- |
| 100% | 7455.538661 | 800000.000000 | No | -- | -- | duration_reached |
| 99% | 7380.983275 | 520166.840411 | No | -- | -- | duration_reached |
| 98% | 7306.427888 | 253694.555954 | No | -- | -- | duration_reached |
| 95% | 7082.761728 | 0 | Yes | 1609.279790401 | 8007.810436268 | earth_impact |
| 90% | 6709.984795 | 0 | Yes | 1071.344454288 | 7680.065865040 | earth_impact |
| 75% | 5591.653996 | 0 | Yes | 682.705725193 | 6725.036357895 | earth_impact |
| 50% | 3727.769331 | 0 | Yes | 516.389248371 | 5277.858345047 | earth_impact |
| 0% | 0 | 0 | Yes | 445.734579563 | 3736.245231949 | earth_impact |

All eight collision classifications match the analytical prediction. The
analytical perigee altitudes of the surviving 99% and 98% orbits are
520162.957153 m and 253690.650250 m, respectively. Sampled numerical minima
are about 3.88 m and 3.91 m higher due to integration and sampling error.

| Fraction | Analytical impact time (s) | Numerical minus analytical time (s) | Numerical minus analytical impact speed (m/s) |
| ---: | ---: | ---: | ---: |
| 95% | 1609.276615510 | +0.003174892 | -0.000247474 |
| 90% | 1071.343591168 | +0.000863121 | -0.000163274 |
| 75% | 682.705519735 | +0.000205458 | +0.000100820 |
| 50% | 516.389167448 | +0.000080923 | +0.000594850 |
| 0% | 445.734531822 | +0.000047741 | +0.001362875 |

The slowest start impacts soonest because it has no tangential motion to bend
its trajectory around Earth. Conversely, reducing circular speed slightly
does not necessarily cause collision: it first lowers perigee. With no drag,
the surviving ideal ellipses do not gradually decay into Earth.

## Validation and reproduction

Before implementation: **110 core tests passed in 0.12 s**.
After implementation: **170 core tests passed in 0.71 s** (60 new cases).

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
.\.venv\Scripts\python.exe experiments\earth_impact.py
```

Tests cover circular and subcircular orbits, exact radial fall time, timestep
convergence, initial surface/underground states, both-outside crossings,
grazing contacts and close misses, curved paths versus endpoint chords,
narrow off-center encounters, first contact before a singular endpoint,
partial final steps, duration limits, metadata, immutable state/history,
rotated contacts, impact velocity, stricter event tolerances, invalid inputs,
and compatibility with the old simulation function. Explicit absolute timing
assertions disable pytest's default relative tolerance.

The existing intentionally unfinished exercise suite is outside the core test
directory. No visualization, dashboard, atmospheric model, commits, or pushes
are part of this milestone.
