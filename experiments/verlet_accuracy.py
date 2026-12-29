"""Measure one 800 km circular orbit; run from the repository root.

    .venv/Scripts/python.exe experiments/verlet_accuracy.py

Requires ORBIT's editable install. Only simulation and sample storage are
timed; metrics and output formatting are excluded. Each timing is the median
of five runs after an untimed warm-up. Timings vary by machine and workload.
"""

from math import hypot
from statistics import median
from time import perf_counter

from orbit.integrator import simulate
from orbit.physics import EARTH_MU_M3_S2, orbital_period
from orbit.state import SatelliteState, circular_state


def specific_energy(state: SatelliteState) -> float:
    """Return kinetic plus potential energy per unit mass, in J/kg."""
    return 0.5 * state.speed()**2 - EARTH_MU_M3_S2 / state.radius()


def main() -> None:
    initial = circular_state(800_000)
    period = orbital_period(initial.radius())
    initial_energy = specific_energy(initial)
    print(f"Initial altitude: {initial.altitude():.0f} m")
    print(f"Theoretical period: {period:.12f} s ({period / 60:.9f} min)")
    print(f"Initial specific energy: {initial_energy:.9f} J/kg")
    print("Times: median of 5 runs after warm-up; includes sample storage")
    print(
        "dt_s,max_altitude_error_m,final_position_error_m,"
        "max_relative_energy_error,steps,median_time_ms"
    )

    for dt in (60, 30, 10, 5, 1):
        simulate(initial, period, dt)  # Untimed warm-up.
        elapsed_times = []
        for repeat in range(5):
            start = perf_counter()
            samples = simulate(initial, period, dt)
            elapsed_times.append(perf_counter() - start)
            if repeat < 4:
                del samples  # Release old samples outside the next timed run.

        altitude_error = max(
            abs(state.altitude() - initial.altitude()) for time, state in samples
        )
        final = samples[-1][1]
        position_error = hypot(final.x - initial.x, final.y - initial.y)
        energy_error = max(
            abs(specific_energy(state) - initial_energy) / abs(initial_energy)
            for time, state in samples
        )
        print(
            f"{dt},{altitude_error:.9f},{position_error:.9f},"
            f"{energy_error:.9e},{len(samples) - 1},{median(elapsed_times) * 1000:.6f}"
        )
        del samples


if __name__ == "__main__":
    main()
