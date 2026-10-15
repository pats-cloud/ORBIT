"""Ideal circular orbits. Distances in meters, time in seconds.

Earth is a spherical body; the satellite has negligible mass. This first
model ignores atmosphere, Earth rotation/oblateness, and other bodies.
"""

from math import isfinite, pi, sqrt

# Fixed educational model constants, not precision mission-design inputs.
EARTH_RADIUS_M = 6_371_000.0
EARTH_MU_M3_S2 = 3.986004418e14  # mu = G * Earth's mass


def _positive(value: float, name: str) -> None:
    if not isfinite(value) or value <= 0:
        raise ValueError(f"{name} must be finite and greater than zero")


def radius_from_altitude(altitude_m: float) -> float:
    """Convert height above our spherical Earth to distance from its center.

    Zero is accepted geometrically, although a surface orbit is not viable.
    """
    if not isfinite(altitude_m) or altitude_m < 0:
        raise ValueError("altitude_m must be finite and nonnegative")
    return EARTH_RADIUS_M + altitude_m


def circular_speed(radius_m: float, mu: float = EARTH_MU_M3_S2) -> float:
    """Return m/s for a circular orbit: v = sqrt(mu / r).

    radius_m is measured from the central body's center, not its surface.
    """
    _positive(radius_m, "radius_m")
    _positive(mu, "mu")
    return sqrt(mu / radius_m)


def orbital_period(radius_m: float, mu: float = EARTH_MU_M3_S2) -> float:
    """Return seconds per circular orbit: T = 2*pi*r / v."""
    speed = circular_speed(radius_m, mu)
    return 2 * pi * radius_m / speed
