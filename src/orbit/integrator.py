"""Advance planar satellite states with the Velocity Verlet method.

Positions are in meters, velocities in m/s, and times in seconds. Gravity
depends only on position. This module does not detect impacts or apply thrust.
"""

from math import isfinite, ulp

from orbit.dynamics import gravitational_acceleration
from orbit.state import SatelliteState


def _time_in_seconds(value: float, name: str, *, allow_zero: bool = False) -> float:
    """Validate a time argument and convert ordinary integers to floats."""
    # bool is a subclass of int, but True/False are not useful time inputs.
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be an int or float in seconds")
    try:
        seconds = float(value)
    except OverflowError as error:
        raise ValueError(f"{name} must fit in a finite float") from error
    if not isfinite(seconds) or seconds < 0 or (seconds == 0 and not allow_zero):
        requirement = "nonnegative" if allow_zero else "positive"
        raise ValueError(f"{name} must be finite and {requirement}")
    return seconds


def velocity_verlet_step(state: SatelliteState, dt: float) -> SatelliteState:
    """Advance one positive timestep and return a new immutable state.

    Use the current acceleration for position, then the average of current
    and new accelerations for velocity. The input state is never modified.

    dt must be finite and greater than zero. Invalid numeric times raise
    ValueError; unsupported types (including bool) raise TypeError. Errors
    from gravity or SatelliteState propagate for singular/nonfinite results.
    """
    if not isinstance(state, SatelliteState):
        raise TypeError("state must be a SatelliteState")
    dt = _time_in_seconds(dt, "dt")

    ax, ay = gravitational_acceleration(state.x, state.y)

    # Position: r_new = r + v*dt + (1/2)*a*dt^2, separately on each axis.
    x = state.x + state.vx * dt + 0.5 * ax * dt * dt
    y = state.y + state.vy * dt + 0.5 * ay * dt * dt

    new_ax, new_ay = gravitational_acceleration(x, y)

    # Velocity: v_new = v + (1/2)*(a + a_new)*dt.
    vx = state.vx + 0.5 * (ax + new_ax) * dt
    vy = state.vy + 0.5 * (ay + new_ay) * dt
    return SatelliteState(x=x, y=y, vx=vx, vy=vy)


def simulate(
    initial_state: SatelliteState, duration: float, dt: float
) -> list[tuple[float, SatelliteState]]:
    """Return (elapsed seconds, state) samples from zero through duration.

    duration must be finite and nonnegative; dt must be finite and positive.
    Both accept int or float, excluding bool. Validation uses the same
    TypeError/ValueError rules as velocity_verlet_step.

    The first sample contains initial_state itself. Zero duration returns
    only that sample. A final partial step lands exactly on duration, and
    every later state is new and immutable. All samples are kept in memory,
    so storage and work grow with the number of steps (roughly duration/dt).
    """
    if not isinstance(initial_state, SatelliteState):
        raise TypeError("initial_state must be a SatelliteState")
    duration = _time_in_seconds(duration, "duration", allow_zero=True)
    dt = _time_in_seconds(dt, "dt")

    samples = [(0.0, initial_state)]
    state = initial_state
    time = 0.0
    step_number = 1
    while time < duration:
        # Multiplication avoids accumulating rounding error by adding dt.
        next_time = min(step_number * dt, duration)

        # Avoid an extra tiny step caused by rounding, e.g. 3 * 0.3 < 0.9.
        # ulp is the spacing between neighboring floats near duration.
        remainder = duration - next_time
        if 0 < remainder <= min(ulp(duration), dt / 2):
            next_time = duration
        if next_time <= time:
            raise ValueError("dt is too small to advance the simulation clock")

        state = velocity_verlet_step(state, next_time - time)
        samples.append((next_time, state))
        time = next_time
        step_number += 1

    return samples
