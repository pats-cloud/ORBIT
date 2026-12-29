"""Specific energy, planar orbital elements, and sampled conservation checks.

All quantities use SI units. 'Specific' means per unit satellite mass.
These diagnostics describe the existing ideal, spherical, two-body model.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from math import atan2, cos, hypot, isfinite, pi, sin, ulp
from statistics import median

from orbit.physics import EARTH_MU_M3_S2
from orbit.state import SatelliteState


def _finite_number(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be an int or float")
    try:
        number = float(value)
    except OverflowError as error:
        raise ValueError(f"{name} must fit in a finite float") from error
    if not isfinite(number):
        raise ValueError(f"{name} must be finite")
    return number


def _radius(state: SatelliteState) -> float:
    if not isinstance(state, SatelliteState):
        raise TypeError("state must be a SatelliteState")
    radius = state.radius()
    if not isfinite(radius) or radius <= 0:
        raise ValueError("state radius must be finite and positive")
    return radius


def _finite_result(value: float) -> float:
    if not isfinite(value):
        raise ValueError("diagnostic result is outside floating-point range")
    return value


def specific_kinetic_energy(state: SatelliteState) -> float:
    """Return v^2/2 in J/kg, always nonnegative."""
    _radius(state)
    speed = state.speed()
    return _finite_result((0.5 * speed) * speed)


def specific_potential_energy(state: SatelliteState) -> float:
    """Return -mu/r in J/kg, choosing zero potential at infinite distance."""
    return _finite_result(-EARTH_MU_M3_S2 / _radius(state))


def total_specific_energy(state: SatelliteState) -> float:
    """Return kinetic plus gravitational potential energy in J/kg."""
    return _finite_result(specific_kinetic_energy(state) + specific_potential_energy(state))


def specific_angular_momentum(state: SatelliteState) -> float:
    """Return signed h_z = x*vy - y*vx in m^2/s; positive is counterclockwise."""
    _radius(state)
    return _finite_result(state.x * state.vy - state.y * state.vx)


def absolute_conservation_error(value: float, reference: float) -> float:
    """Return |value-reference|, in the same units as the supplied invariant."""
    value = _finite_number(value, "value")
    reference = _finite_number(reference, "reference")
    return _finite_result(abs(value - reference))


def relative_conservation_error(value: float, reference: float) -> float | None:
    """Return absolute error / |reference|; return None for a zero reference.

    Even 0/0 is undefined here. Use absolute error when the reference is zero;
    relative errors near a nonzero but tiny reference can be very large.
    """
    error = absolute_conservation_error(value, reference)
    if reference == 0:
        return None
    return _finite_result(error / abs(reference))


def orbital_eccentricity(state: SatelliteState) -> float:
    """Return the magnitude of e = (v cross h)/mu - r/radius.

    The vector form avoids subtracting nearly equal terms under a square
    root for circular orbits. It also supports parabolic and hyperbolic
    states; radial motion has e=1 even when its energy is negative.
    """
    radius = _radius(state)
    h = specific_angular_momentum(state)
    ex = state.vy * h / EARTH_MU_M3_S2 - state.x / radius
    ey = -state.vx * h / EARTH_MU_M3_S2 - state.y / radius
    return _finite_result(hypot(ex, ey))


def semi_major_axis(state: SatelliteState) -> float | None:
    """Return a=-mu/(2*energy) in meters for a nondegenerate bound ellipse.

    Circles are included. Return None for unbound or radial states. Energies
    within 16 floating-point spacings of zero, measured on the kinetic or
    potential energy scale, are classified as marginal rather than assigned
    a numerically unreliable, enormous ellipse.
    """
    kinetic = specific_kinetic_energy(state)
    potential = specific_potential_energy(state)
    energy = kinetic + potential
    uncertainty = 16 * ulp(max(kinetic, abs(potential)))
    if energy >= -uncertainty or specific_angular_momentum(state) == 0:
        return None
    return _finite_result(-0.5 * EARTH_MU_M3_S2 / energy)


def _checked_samples(
    samples: Iterable[tuple[float, SatelliteState]],
) -> list[tuple[float, SatelliteState]]:
    checked = []
    for time, state in samples:
        time = _finite_number(time, "sample time")
        if time < 0 or (checked and time <= checked[-1][0]):
            raise ValueError("sample times must be nonnegative and strictly increasing")
        _radius(state)
        checked.append((time, state))
    if not checked:
        raise ValueError("at least one timestamped state is required")
    return checked


def _observed_period(samples: list[tuple[float, SatelliteState]]) -> float | None:
    initial = samples[0][1]
    if semi_major_axis(initial) is None:
        return None
    direction = 1 if specific_angular_momentum(initial) > 0 else -1
    previous_time = samples[0][0]
    previous_angle = atan2(initial.y, initial.x)
    phase = 0.0
    next_turn = 2 * pi
    crossings = [previous_time]
    for time, state in samples[1:]:
        angle = atan2(state.y, state.x)
        change = angle - previous_angle
        # Wrap the angle difference across the -pi/pi branch cut.
        advance = direction * atan2(sin(change), cos(change))
        if advance < -1e-12 or abs(abs(advance) - pi) < 1e-12:
            return None  # Reversal or an ambiguous half-turn sample.
        advance = max(0.0, advance)
        new_phase = phase + advance
        if new_phase >= next_turn:
            fraction = (next_turn - phase) / advance
            crossings.append(previous_time + fraction * (time - previous_time))
            next_turn += 2 * pi
        phase = new_phase
        previous_time, previous_angle = time, angle
    periods = [end - start for start, end in zip(crossings, crossings[1:])]
    return median(periods) if periods else None


def estimate_orbital_period(
    samples: Iterable[tuple[float, SatelliteState]],
) -> float | None:
    """Estimate the median full-revolution time from timestamped positions.

    Interpolate crossings of the initial radial direction after each 2*pi
    of unwrapped angle. Return None for non-elliptical initial states, no
    completed turn, or a detected angular reversal/ambiguous half-turn.
    Sampling must resolve each angular advance to less than pi; undersampled
    multi-turn motion can alias and cannot be reconstructed from positions.
    This measures numerical revolution time, not a Kepler-period formula.
    """
    return _observed_period(_checked_samples(samples))


@dataclass(frozen=True)
class DiagnosticsSummary:
    """Sampled extrema and conservation errors relative to the first state.

    Energy: J/kg; angular momentum: m^2/s; altitude: m; speed: m/s; time: s.
    Relative errors are dimensionless fractions, or None for zero references.
    Altitude/speed extrema are over the provided samples, not a dense curve.
    """

    sample_count: int
    duration: float
    initial_energy: float
    final_energy: float
    max_absolute_energy_error: float
    max_relative_energy_error: float | None
    initial_angular_momentum: float
    final_angular_momentum: float
    max_absolute_angular_momentum_error: float
    max_relative_angular_momentum_error: float | None
    minimum_altitude: float
    maximum_altitude: float
    minimum_speed: float
    maximum_speed: float
    estimated_orbital_period: float | None


def summarize_diagnostics(
    samples: Iterable[tuple[float, SatelliteState]],
) -> DiagnosticsSummary:
    """Summarize a nonempty history without changing its immutable states.

    Accepts simulate() output or SimulationResult.states. Times must be
    finite, nonnegative, and strictly increasing; a single sample is valid.
    """
    samples = _checked_samples(samples)
    energies = [total_specific_energy(state) for time, state in samples]
    momenta = [specific_angular_momentum(state) for time, state in samples]
    altitudes = [state.altitude() for time, state in samples]
    speeds = [_finite_result(state.speed()) for time, state in samples]
    energy_error = max(absolute_conservation_error(e, energies[0]) for e in energies)
    momentum_error = max(absolute_conservation_error(h, momenta[0]) for h in momenta)
    return DiagnosticsSummary(
        sample_count=len(samples), duration=samples[-1][0] - samples[0][0],
        initial_energy=energies[0], final_energy=energies[-1],
        max_absolute_energy_error=energy_error,
        max_relative_energy_error=(
            _finite_result(energy_error / abs(energies[0])) if energies[0] != 0 else None
        ),
        initial_angular_momentum=momenta[0], final_angular_momentum=momenta[-1],
        max_absolute_angular_momentum_error=momentum_error,
        max_relative_angular_momentum_error=(
            _finite_result(momentum_error / abs(momenta[0])) if momenta[0] != 0 else None
        ),
        minimum_altitude=min(altitudes), maximum_altitude=max(altitudes),
        minimum_speed=min(speeds), maximum_speed=max(speeds),
        estimated_orbital_period=_observed_period(samples),
    )
