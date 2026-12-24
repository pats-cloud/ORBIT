"""An instantaneous snapshot of a satellite in the orbital plane."""

from dataclasses import dataclass
from math import hypot, isfinite

from orbit.physics import EARTH_RADIUS_M, circular_speed, radius_from_altitude


@dataclass(frozen=True)
class SatelliteState:
    """Earth-centered position in meters and velocity in meters per second."""

    x: float
    y: float
    vx: float
    vy: float

    def __post_init__(self) -> None:
        if not all(isfinite(n) for n in (self.x, self.y, self.vx, self.vy)):
            raise ValueError("Position and velocity must be finite")
        if self.radius() == 0:
            raise ValueError("Gravity is undefined at Earth's center")

    def speed(self) -> float:
        return hypot(self.vx, self.vy)

    def radius(self) -> float:
        return hypot(self.x, self.y)

    def altitude(self) -> float:
        """Signed height above Earth's surface, useful for detecting impact."""
        return self.radius() - EARTH_RADIUS_M


def circular_state(altitude_m: float) -> SatelliteState:
    """Start on the positive x-axis, traveling upward (counterclockwise)."""
    radius = radius_from_altitude(altitude_m)
    return SatelliteState(x=radius, y=0.0, vx=0.0, vy=circular_speed(radius))
