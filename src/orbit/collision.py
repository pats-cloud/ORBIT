"""Earth contact along each Velocity Verlet step's quadratic position path.

This detects contact with the numerical path, not an exact Kepler trajectory.
Choose a small timestep for physical accuracy; see docs/MILESTONE_2_4.md.
"""

from dataclasses import dataclass
from math import hypot, isfinite, ulp
from typing import Literal

from orbit.dynamics import gravitational_acceleration
from orbit.integrator import _time_in_seconds, velocity_verlet_step
from orbit.physics import EARTH_RADIUS_M
from orbit.state import SatelliteState


# A micrometer permits floating-point rounding at a grazing contact.
SURFACE_TOLERANCE_M = 1e-6
TerminationReason = Literal["duration_reached", "earth_impact", "initial_below_surface"]


@dataclass(frozen=True)
class SimulationResult:
    """Immutable history and termination metadata, using SI units.

    Impact velocity is the incoming velocity; no bounce or landing is modeled.
    For an initially buried state, impact metadata describes that initial
    overlap at time zero, not a reconstructed historical surface crossing.
    """

    states: tuple[tuple[float, SatelliteState], ...]
    termination_reason: TerminationReason
    impact_time: float | None = None
    impact_position: tuple[float, float] | None = None
    impact_velocity: tuple[float, float] | None = None


def _validate_state(state: SatelliteState) -> None:
    if not isinstance(state, SatelliteState):
        raise TypeError("state must be a SatelliteState")
    if not isfinite(state.radius()):
        raise ValueError("state radius must be finite")


def _polynomial_value(coefficients: list[float], x: float) -> float:
    """Evaluate c0 + c1*x + ... using nested multiplication (Horner's rule)."""
    value = 0.0
    for coefficient in reversed(coefficients):
        value = value * x + coefficient
    return value


def _unit_interval_roots(coefficients: list[float]) -> list[float]:
    """Find real roots in [0, 1] for polynomials of degree at most three.

    Derivative roots divide a polynomial into monotone intervals. Bisection
    finds sign-changing roots there; near-zero values at derivative roots
    also capture repeated roots. Recursion stops at a linear polynomial.
    """
    coefficients = coefficients.copy()
    while len(coefficients) > 1 and coefficients[-1] == 0:
        coefficients.pop()
    if len(coefficients) == 1:
        return []
    scale = max(abs(value) for value in coefficients)
    coefficients = [value / scale for value in coefficients]
    if len(coefficients) == 2:
        root = -coefficients[0] / coefficients[1]
        return [root] if 0 <= root <= 1 else []

    derivative = [i * coefficients[i] for i in range(1, len(coefficients))]
    cuts = sorted({0.0, *_unit_interval_roots(derivative), 1.0})
    roots = [x for x in cuts if abs(_polynomial_value(coefficients, x)) <= 1e-14]
    for left, right in zip(cuts, cuts[1:]):
        left_value = _polynomial_value(coefficients, left)
        right_value = _polynomial_value(coefficients, right)
        if (left_value == 0 or right_value == 0
                or (left_value < 0) == (right_value < 0)):
            continue
        # Stop when floating-point endpoints can no longer be separated.
        while True:
            middle = (left + right) / 2
            if middle == left or middle == right:
                break
            middle_value = _polynomial_value(coefficients, middle)
            if middle_value == 0:
                left = right = middle
                break
            if (left_value < 0) != (middle_value < 0):
                right = middle
            else:
                left, left_value = middle, middle_value
        roots.append((left + right) / 2)
    return sorted(set(roots))


def find_earth_impact(
    state: SatelliteState, dt: float, *, time_tolerance: float = 1e-6
) -> tuple[float, SatelliteState] | None:
    """Return the first (elapsed seconds, contact state) within one step.

    Search r(t) = r0 + v0*t + a0*t^2/2 for 0 <= t <= dt. Stationary points
    of squared radius split this curved path into monotone-radius intervals,
    allowing detection even if both endpoints are outside Earth.

    Crossing times are bisected to time_tolerance seconds (or floating-point
    resolution). A grazing minimum within SURFACE_TOLERANCE_M is contact.
    Position is projected onto the surface; velocity uses a partial Verlet
    update. Initially on/below the surface returns (0, state) unchanged.

    dt and time_tolerance must be finite and positive, with the same numeric
    type rules as the integrator. Extremely large, unrepresentable swept
    paths raise ValueError. This refinement does not remove integration error.
    """
    _validate_state(state)
    dt = _time_in_seconds(dt, "dt")
    time_tolerance = _time_in_seconds(time_tolerance, "time_tolerance")
    if state.radius() <= EARTH_RADIUS_M:
        return 0.0, state

    ax, ay = gravitational_acceleration(state.x, state.y)
    # Use dimensionless position p(u) = p + b*u + c*u^2, where u = t/dt.
    px, py = state.x / EARTH_RADIUS_M, state.y / EARTH_RADIUS_M
    bx, by = state.vx * dt / EARTH_RADIUS_M, state.vy * dt / EARTH_RADIUS_M
    cx = 0.5 * ax * dt * dt / EARTH_RADIUS_M
    cy = 0.5 * ay * dt * dt / EARTH_RADIUS_M
    # d(|p(u)|^2)/du is cubic; its roots locate every radial turning point.
    derivative = [
        2 * (px * bx + py * by),
        2 * (bx * bx + by * by + 2 * (px * cx + py * cy)),
        6 * (bx * cx + by * cy),
        4 * (cx * cx + cy * cy),
    ]
    if not all(isfinite(value) for value in derivative):
        raise ValueError("swept path is outside floating-point range; reduce dt")

    def position(u: float) -> tuple[float, float]:
        return px + bx * u + cx * u * u, py + by * u + cy * u * u

    def height(u: float) -> float:
        return (hypot(*position(u)) - 1) * EARTH_RADIUS_M

    cuts = sorted({0.0, *_unit_interval_roots(derivative), 1.0})
    contact_u = None
    for left, right in zip(cuts, cuts[1:]):
        right_height = height(right)
        if right_height > SURFACE_TOLERANCE_M:
            continue
        if right_height >= 0:
            # Tangency (or contact at the endpoint), with no sign change.
            contact_u = right
        else:
            # This is the first outside-to-inside interval, in time order.
            while True:
                middle = (left + right) / 2
                if (right - left) * dt <= time_tolerance or middle in (left, right):
                    break
                if height(middle) > 0:
                    left = middle
                else:
                    right = middle
            contact_u = (left + right) / 2
        break
    if contact_u is None:
        return None

    elapsed = contact_u * dt
    x, y = position(contact_u)
    radius = hypot(x, y)
    x, y = x * EARTH_RADIUS_M / radius, y * EARTH_RADIUS_M / radius
    contact_ax, contact_ay = gravitational_acceleration(x, y)
    contact = SatelliteState(
        x=x, y=y,
        vx=state.vx + 0.5 * (ax + contact_ax) * elapsed,
        vy=state.vy + 0.5 * (ay + contact_ay) * elapsed,
    )
    return elapsed, contact


def _impact_result(
    samples: list[tuple[float, SatelliteState]], reason: TerminationReason
) -> SimulationResult:
    time, state = samples[-1]
    return SimulationResult(
        states=tuple(samples), termination_reason=reason, impact_time=time,
        impact_position=(state.x, state.y), impact_velocity=(state.vx, state.vy),
    )


def simulate_until_impact(
    initial_state: SatelliteState, duration: float, dt: float,
    *, time_tolerance: float = 1e-6,
) -> SimulationResult:
    """Simulate until first Earth contact or duration, returning metadata.

    Includes t=0 and the final/impact state, with no post-impact samples.
    An initial surface state terminates immediately, even if moving outward.
    A below-surface state reports initial_below_surface and preserves its
    actual position. Initial overlap takes precedence over zero duration.

    duration may be zero; dt and time_tolerance must be positive. All times
    must be finite. Existing simulate() keeps its original no-collision API.
    """
    _validate_state(initial_state)
    duration = _time_in_seconds(duration, "duration", allow_zero=True)
    dt = _time_in_seconds(dt, "dt")
    time_tolerance = _time_in_seconds(time_tolerance, "time_tolerance")
    samples = [(0.0, initial_state)]
    if initial_state.radius() <= EARTH_RADIUS_M:
        reason = (
            "earth_impact" if initial_state.radius() == EARTH_RADIUS_M
            else "initial_below_surface"
        )
        return _impact_result(samples, reason)

    state, time, step_number = initial_state, 0.0, 1
    while time < duration:
        next_time = min(step_number * dt, duration)
        remainder = duration - next_time
        if 0 < remainder <= min(ulp(duration), dt / 2):
            next_time = duration
        if next_time <= time:
            raise ValueError("dt is too small to advance the simulation clock")
        step_dt = next_time - time
        impact = find_earth_impact(state, step_dt, time_tolerance=time_tolerance)
        if impact is not None:
            elapsed, contact = impact
            samples.append((min(time + elapsed, next_time), contact))
            return _impact_result(samples, "earth_impact")
        state = velocity_verlet_step(state, step_dt)
        samples.append((next_time, state))
        time, step_number = next_time, step_number + 1
    return SimulationResult(tuple(samples), "duration_reached")
