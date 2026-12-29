"""Compare eight 800 km launches with ideal two-body collision predictions.

Run from the repository root with the existing editable installation:
    .venv/Scripts/python.exe experiments/earth_impact.py

All runs use dt=1 s and duration=12000 s. No drag or Earth rotation is included.
"""

from math import acos, hypot, pi, sin, sqrt

from orbit.collision import simulate_until_impact
from orbit.physics import EARTH_MU_M3_S2, EARTH_RADIUS_M
from orbit.state import SatelliteState, circular_state


def analytical_prediction(fraction: float) -> tuple[float, float | None, float | None]:
    """Return (perigee radius, first impact time, impact speed) in SI units.

    Applies only to purely tangential starts at 800 km, with 0 <= fraction <= 1.
    The zero-speed case uses the exact radial fall solution separately.
    """
    if not 0 <= fraction <= 1:
        raise ValueError("fraction must be between zero and one")
    circular = circular_state(800_000)
    radius = circular.radius()
    speed = fraction * circular.speed()
    semimajor_axis = radius / (2 - fraction**2)
    eccentricity = 1 - fraction**2
    perigee = radius * fraction**2 / (2 - fraction**2)
    if perigee > EARTH_RADIUS_M:
        return perigee, None, None

    if fraction == 0:
        ratio = EARTH_RADIUS_M / radius
        impact_time = sqrt(radius**3 / (2 * EARTH_MU_M3_S2)) * (
            acos(sqrt(ratio)) + sqrt(ratio * (1 - ratio))
        )
    else:
        # Start at apogee (E=pi). Choose the inbound branch E in [pi, 2*pi].
        cosine = (1 - EARTH_RADIUS_M / semimajor_axis) / eccentricity
        eccentric_anomaly = 2 * pi - acos(max(-1, min(1, cosine)))
        mean_anomaly = eccentric_anomaly - eccentricity * sin(eccentric_anomaly)
        mean_motion = sqrt(EARTH_MU_M3_S2 / semimajor_axis**3)
        impact_time = (mean_anomaly - pi) / mean_motion
    impact_speed = sqrt(
        speed**2 + 2 * EARTH_MU_M3_S2 * (1 / EARTH_RADIUS_M - 1 / radius)
    )
    return perigee, impact_time, impact_speed


def main() -> None:
    circular = circular_state(800_000)
    threshold = sqrt(2 * EARTH_RADIUS_M / (circular.radius() + EARTH_RADIUS_M))
    print(f"Circular speed: {circular.speed():.9f} m/s")
    print(f"Surface-grazing threshold: {100 * threshold:.9f}% of circular speed")
    print("dt=1 s; duration=12000 s; impact refinement tolerance=1e-6 s")
    print(
        "fraction_percent,initial_speed_m_s,minimum_altitude_m,impact,"
        "impact_time_s,impact_speed_m_s,termination_reason"
    )
    comparisons = []
    for fraction in (1, 0.99, 0.98, 0.95, 0.90, 0.75, 0.50, 0):
        initial = SatelliteState(circular.x, 0, 0, fraction * circular.vy)
        result = simulate_until_impact(initial, 12_000, 1)
        minimum = min(state.altitude() for time, state in result.states)
        if abs(minimum) < 1e-6:
            minimum = 0.0  # Suppress nanometer-level projection roundoff in output.
        impact = result.impact_time is not None
        time_text = f"{result.impact_time:.9f}" if impact else "--"
        impact_speed = hypot(*result.impact_velocity) if impact else None
        speed_text = f"{impact_speed:.9f}" if impact else "--"
        print(
            f"{100 * fraction:.0f},{initial.speed():.6f},{minimum:.6f},"
            f"{impact},{time_text},{speed_text},{result.termination_reason}"
        )
        perigee, exact_time, exact_speed = analytical_prediction(fraction)
        exact_text = f"{exact_time:.9f}" if exact_time is not None else "--"
        comparable = impact and exact_time is not None
        time_error = f"{result.impact_time - exact_time:+.9f}" if comparable else "--"
        speed_error = f"{impact_speed - exact_speed:+.9f}" if comparable else "--"
        comparisons.append(
            f"{100 * fraction:.0f},{perigee - EARTH_RADIUS_M:.6f},"
            f"{exact_time is not None},{exact_text},{time_error},{speed_error}"
        )

    print("Analytical comparison (signed errors = numerical minus analytical):")
    print(
        "fraction_percent,analytical_perigee_altitude_m,predicted_impact,"
        "analytical_impact_time_s,time_error_s,speed_error_m_s"
    )
    for row in comparisons:
        print(row)


if __name__ == "__main__":
    main()
