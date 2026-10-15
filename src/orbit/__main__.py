"""Run with python -m orbit after installing the project."""
from orbit.physics import circular_speed, orbital_period, radius_from_altitude


def main() -> None:
    altitude_km = 400.0  # Try 800.0 next. Predict the changes first!
    radius_m = radius_from_altitude(altitude_km * 1000)
    print(f"Altitude: {altitude_km:.0f} km")
    print(f"Circular speed: {circular_speed(radius_m) / 1000:.3f} km/s")
    print(f"Orbital period: {orbital_period(radius_m) / 60:.2f} minutes")


if __name__ == "__main__":
    main()
