"""Your implementation space. See docs/LEARNING.md for derivations.

Replace each raise statement with your own validation and calculation.
These functions are intentionally unfinished and are not used by the demo.
"""
from orbit.physics import EARTH_MU_M3_S2


def escape_speed(radius_m: float, mu: float = EARTH_MU_M3_S2) -> float:
    """Return escape speed in m/s; reject nonpositive or nonfinite inputs."""
    raise NotImplementedError("Exercise 1: derive from zero total energy")


def specific_orbital_energy(radius_m: float, mu: float = EARTH_MU_M3_S2) -> float:
    """Return circular-orbit energy per mass (J/kg); validate both inputs."""
    raise NotImplementedError("Exercise 2: combine kinetic and potential energy")
