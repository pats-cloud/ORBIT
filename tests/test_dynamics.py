import math

import pytest

from orbit.dynamics import gravitational_acceleration
from orbit.physics import EARTH_MU_M3_S2, EARTH_RADIUS_M


@pytest.mark.parametrize(
    "x, y, expected",
    [
        (10_000_000, 0, (-3.986004418, 0)),
        (-10_000_000, 0, (3.986004418, 0)),
        (0, 10_000_000, (0, -3.986004418)),
        (0, -10_000_000, (0, 3.986004418)),
    ],
)
def test_axis_reference_values(x, y, expected):
    # At r = 10^7 m, mu/r^2 = 3.986004418 m/s^2.
    result = gravitational_acceleration(x, y)
    assert isinstance(result, tuple)
    assert result == pytest.approx(expected)


@pytest.mark.parametrize("x_sign, y_sign", [(1, 1), (-1, 1), (-1, -1), (1, -1)])
def test_all_quadrants_point_toward_the_center(x_sign, y_sign):
    # A 6-8-10 triangle gives r = 10^7 m and direction fractions 0.6 and 0.8.
    x, y = x_sign * 6_000_000, y_sign * 8_000_000
    ax, ay = gravitational_acceleration(x, y)
    assert ax == pytest.approx(-x_sign * 2.3916026508)
    assert ay == pytest.approx(-y_sign * 3.1888035344)

    # A zero 2D cross product means parallel; a negative dot product means inward.
    assert x * ay - y * ax == pytest.approx(0, abs=1e-7)
    assert x * ax + y * ay < 0


@pytest.mark.parametrize("altitude_m", [0, 400_000, 800_000, 35_786_000])
def test_magnitude_at_physical_distances(altitude_m):
    radius_m = EARTH_RADIUS_M + altitude_m
    ax, ay = gravitational_acceleration(0.6 * radius_m, 0.8 * radius_m)
    assert math.hypot(ax, ay) == pytest.approx(EARTH_MU_M3_S2 / radius_m**2)


def test_reflection_and_rotation_symmetry():
    x, y = 7_000_000, 2_000_000
    ax, ay = gravitational_acceleration(x, y)
    assert gravitational_acceleration(-x, y) == pytest.approx((-ax, ay))
    assert gravitational_acceleration(x, -y) == pytest.approx((ax, -ay))
    assert gravitational_acceleration(-x, -y) == pytest.approx((-ax, -ay))
    assert gravitational_acceleration(-y, x) == pytest.approx((-ay, ax))


@pytest.mark.parametrize("scale", [0.5, 2, 3, 10])
def test_inverse_square_behavior(scale):
    x, y = -12_000_000, 16_000_000
    ax, ay = gravitational_acceleration(x, y)
    scaled = gravitational_acceleration(scale * x, scale * y)
    assert scaled == pytest.approx((ax / scale**2, ay / scale**2))


@pytest.mark.parametrize("x, y", [(0, 0), (-0.0, 0.0), (0.0, -0.0)])
def test_origin_is_rejected(x, y):
    with pytest.raises(ValueError, match="center"):
        gravitational_acceleration(x, y)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
@pytest.mark.parametrize("axis", [0, 1])
def test_nonfinite_coordinates_are_rejected(bad, axis):
    position = [7_000_000, 2_000_000]
    position[axis] = bad
    with pytest.raises(ValueError, match="finite"):
        gravitational_acceleration(*position)


@pytest.mark.parametrize("bad", [None, "7000000", 1 + 2j, [7_000_000]])
@pytest.mark.parametrize("axis", [0, 1])
def test_nonnumeric_or_complex_coordinates_are_rejected(bad, axis):
    position = [7_000_000, 2_000_000]
    position[axis] = bad
    with pytest.raises(TypeError):
        gravitational_acceleration(*position)


@pytest.mark.parametrize(
    "x, y",
    [
        (1.7e308, 1.7e308),  # The distance cannot fit in a float.
        (1e-200, 0),  # The acceleration overflows to infinity.
        (0, 1e-200),
        (1e200, 0),  # The acceleration underflows to zero.
        (0, 1e200),
    ],
)
def test_unrepresentable_distance_or_magnitude_is_rejected(x, y):
    with pytest.raises(ValueError, match="floating-point"):
        gravitational_acceleration(x, y)


def test_large_but_representable_distance():
    # Squaring this radius would overflow, but its acceleration still fits.
    ax, ay = gravitational_acceleration(1e155, 0)
    assert math.isfinite(ax)
    assert ax == pytest.approx(-3.986004418e-296, rel=1e-12, abs=0)
    assert ay == 0
