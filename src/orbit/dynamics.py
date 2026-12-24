"""Two-dimensional gravity with Earth's center at the origin.

Use the same spherical-Earth, negligible-satellite-mass model as physics.py.
The point-mass formula is intended for positions at or above Earth's surface;
inside Earth it is only a mathematical extension, not an interior-Earth model.
"""

from math import hypot, isfinite

from orbit.physics import EARTH_MU_M3_S2


def gravitational_acceleration(x: float, y: float) -> tuple[float, float]:
    """Return (ax, ay) in m/s^2 for a position (x, y) in meters.

    Positive x points right and positive y points up. Coordinates are measured
    from Earth's center, not its surface. Negative coordinates are valid.

    Raise ValueError for nonfinite coordinates, the origin, or a distance or
    acceleration magnitude outside the finite, positive floating-point range.
    Nonnumeric inputs raise TypeError; strings are not converted to numbers.
    """
    if not isfinite(x) or not isfinite(y):
        raise ValueError("x and y must be finite real numbers")

    # Pythagorean distance, computed without squaring large coordinates.
    radius_m = hypot(x, y)
    if radius_m == 0:
        raise ValueError("gravity is undefined at Earth's center")
    if not isfinite(radius_m):
        raise ValueError("distance is too large for floating-point arithmetic")

    # Newton's law: acceleration magnitude = mu / r^2.
    # Divide twice to avoid overflowing or underflowing an intermediate r^2.
    magnitude_m_s2 = (EARTH_MU_M3_S2 / radius_m) / radius_m
    if not isfinite(magnitude_m_s2) or magnitude_m_s2 == 0:
        raise ValueError("acceleration magnitude is outside floating-point range")

    # (x/r, y/r) points outward with length 1; minus signs point inward.
    ax = -magnitude_m_s2 * (x / radius_m)
    ay = -magnitude_m_s2 * (y / radius_m)
    return ax, ay
