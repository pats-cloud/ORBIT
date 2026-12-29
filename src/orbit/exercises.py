"""Worked examples for the orbital energy exercises in docs/LEARNING.md."""

from math import sqrt

from orbit.physics import EARTH_MU_M3_S2, _positive, circular_speed


def escape_speed(radius_m: float, mu: float = EARTH_MU_M3_S2) -> float:
    """Return escape speed in m/s; reject nonpositive or nonfinite inputs."""
    # At escape, v²/2 = mu/r and the energy at infinity is zero.
    return sqrt(2) * circular_speed(radius_m, mu)


def specific_orbital_energy(radius_m: float, mu: float = EARTH_MU_M3_S2) -> float:
    """Return circular-orbit energy per mass (J/kg); validate both inputs."""
    _positive(radius_m, "radius_m")
    _positive(mu, "mu")
    # In a circular orbit v² = mu/r, so v²/2 - mu/r = -mu/(2r).
    return -0.5 * (mu / radius_m)
