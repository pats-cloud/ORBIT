"""Ten-orbit conservation study with independent analytical references.

Run from the repository root with ORBIT installed in editable mode:
    .venv/Scripts/python.exe experiments/conservation_analysis.py

Writes comparison and per-orbit energy CSVs to experiments/results by default.
Timing includes integration and sample storage, excluding diagnostic analysis,
CSV output, and startup. It is the median of three runs after a warm-up.
"""

import argparse
from bisect import bisect_left, bisect_right
import csv
from math import fsum, hypot, pi, sqrt
from pathlib import Path
from statistics import median
from time import perf_counter

from orbit.diagnostics import (
    orbital_eccentricity, semi_major_axis, summarize_diagnostics, total_specific_energy,
)
from orbit.integrator import simulate
from orbit.physics import EARTH_MU_M3_S2, EARTH_RADIUS_M
from orbit.state import SatelliteState


FRACTIONS = (0.98, 0.99, 1.0, 1.05, 1.10)
TIMESTEPS = (1, 5, 10, 30)
ORBITS = 10


def analytical_reference(fraction: float) -> dict[str, float]:
    """Closed-form predictions for a purely tangential 800 km launch.

    These use the launch fraction directly, independently of the diagnostics
    module's state-vector energy, eccentricity, and semimajor-axis routines.
    """
    radius = EARTH_RADIUS_M + 800_000
    speed = fraction * sqrt(EARTH_MU_M3_S2 / radius)
    axis = radius / (2 - fraction**2)
    eccentricity = abs(1 - fraction**2)
    perigee, apogee = axis * (1 - eccentricity), axis * (1 + eccentricity)
    momentum = radius * speed
    return {
        "analytical_eccentricity": eccentricity,
        "analytical_semi_major_axis_m": axis,
        "analytical_period_s": 2 * pi * sqrt(axis**3 / EARTH_MU_M3_S2),
        "analytical_energy_j_kg": EARTH_MU_M3_S2 / radius * (fraction**2 / 2 - 1),
        "analytical_angular_momentum_m2_s": momentum,
        "analytical_min_altitude_m": perigee - EARTH_RADIUS_M,
        "analytical_max_altitude_m": apogee - EARTH_RADIUS_M,
        "analytical_min_speed_m_s": momentum / apogee,
        "analytical_max_speed_m_s": momentum / perigee,
    }


def _interpolate(times: list[float], values: list[float], target: float) -> float:
    index = bisect_left(times, target)
    if index == 0 or times[index] == target:
        return values[index]
    fraction = (target - times[index - 1]) / (times[index] - times[index - 1])
    return values[index - 1] + fraction * (values[index] - values[index - 1])


def energy_by_orbit(samples, period: float, fraction: float, dt: float):
    """Measure signed energy envelopes and phase-aligned endpoint errors.

    Orbit bins use the analytical period. Energy error is interpolated at
    their boundaries, avoiding comparison of differently rounded timestamps.
    """
    times = [time for time, state in samples]
    initial_energy = total_specific_energy(samples[0][1])
    errors = [
        (total_specific_energy(state) - initial_energy) / abs(initial_energy)
        for time, state in samples
    ]
    rows = []
    endpoints = [0.0]
    for orbit in range(1, ORBITS + 1):
        start, end = (orbit - 1) * period, orbit * period
        start_error = _interpolate(times, errors, start)
        end_error = _interpolate(times, errors, end)
        values = errors[bisect_left(times, start):bisect_right(times, end)]
        values.extend((start_error, end_error))
        rows.append({
            "circular_speed_fraction": fraction, "dt_s": dt, "orbit_number": orbit,
            "start_time_s": start, "end_time_s": end,
            "start_signed_relative_energy_error": start_error,
            "end_signed_relative_energy_error": end_error,
            "minimum_signed_relative_energy_error": min(values),
            "maximum_signed_relative_energy_error": max(values),
            "peak_to_peak_relative_energy_error": max(values) - min(values),
        })
        endpoints.append(end_error)

    # Least-squares slope through errors at t=0, T, 2T, ..., 10T.
    # A small slope over ten turns is evidence, not a long-term drift guarantee.
    mean_orbit = ORBITS / 2
    mean_error = fsum(endpoints) / len(endpoints)
    slope = fsum(
        (index - mean_orbit) * (error - mean_error)
        for index, error in enumerate(endpoints)
    ) / fsum((index - mean_orbit)**2 for index in range(ORBITS + 1))
    return rows, slope


def run_case(fraction: float, dt: float, repeats: int):
    reference = analytical_reference(fraction)
    if reference["analytical_min_altitude_m"] <= 0:
        raise ValueError("this conservation experiment requires an orbit above Earth")
    radius = EARTH_RADIUS_M + 800_000
    initial = SatelliteState(radius, 0, 0, fraction * sqrt(EARTH_MU_M3_S2 / radius))
    period = reference["analytical_period_s"]
    duration = ORBITS * period
    simulate(initial, duration, dt)  # Untimed warm-up.
    runtimes = []
    for repeat in range(repeats):
        start = perf_counter()
        samples = simulate(initial, duration, dt)
        runtimes.append(perf_counter() - start)
        if repeat < repeats - 1:
            del samples  # Cleanup is outside the next timed integration.

    summary = summarize_diagnostics(samples)
    orbit_rows, slope = energy_by_orbit(samples, period, fraction, dt)
    first_span = orbit_rows[0]["peak_to_peak_relative_energy_error"]
    last_span = orbit_rows[-1]["peak_to_peak_relative_energy_error"]
    final = samples[-1][1]
    row = {
        "circular_speed_fraction": fraction, "dt_s": dt, "orbits": ORBITS,
        **reference,
        "diagnostic_initial_eccentricity": orbital_eccentricity(initial),
        "diagnostic_initial_semi_major_axis_m": semi_major_axis(initial),
        "initial_energy_j_kg": summary.initial_energy,
        "final_energy_j_kg": summary.final_energy,
        "initial_energy_minus_analytical_j_kg": summary.initial_energy - reference["analytical_energy_j_kg"],
        "max_absolute_energy_error_j_kg": summary.max_absolute_energy_error,
        "max_relative_energy_error": summary.max_relative_energy_error,
        "initial_angular_momentum_m2_s": summary.initial_angular_momentum,
        "final_angular_momentum_m2_s": summary.final_angular_momentum,
        "max_absolute_angular_momentum_error_m2_s": summary.max_absolute_angular_momentum_error,
        "max_relative_angular_momentum_error": summary.max_relative_angular_momentum_error,
        "minimum_altitude_m": summary.minimum_altitude,
        "maximum_altitude_m": summary.maximum_altitude,
        "minimum_speed_m_s": summary.minimum_speed,
        "maximum_speed_m_s": summary.maximum_speed,
        "observed_period_s": summary.estimated_orbital_period,
        "final_position_error_m": hypot(final.x - initial.x, final.y - initial.y),
        "duration_s": summary.duration, "integration_steps": len(samples) - 1,
        "median_execution_time_s": median(runtimes), "timing_repeats": repeats,
        "minimum_signed_relative_energy_error": min(r["minimum_signed_relative_energy_error"] for r in orbit_rows),
        "maximum_signed_relative_energy_error": max(r["maximum_signed_relative_energy_error"] for r in orbit_rows),
        "final_signed_relative_energy_error": orbit_rows[-1]["end_signed_relative_energy_error"],
        "first_orbit_energy_span": first_span, "last_orbit_energy_span": last_span,
        "last_to_first_energy_span_ratio": last_span / first_span if first_span else None,
        "energy_endpoint_slope_per_orbit": slope,
    }
    return row, orbit_rows


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).parent / "results")
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    args.output_dir.mkdir(parents=True, exist_ok=True)

    rows, orbit_rows = [], []
    print("Timing: median integration+storage time after warm-up; diagnostics excluded.", flush=True)
    print("fraction,dt_s,e,period_s,max_rel_energy,max_rel_h,min_alt_m,max_alt_m,position_error_m,time_s", flush=True)
    for fraction in FRACTIONS:
        for dt in TIMESTEPS:
            row, per_orbit = run_case(fraction, dt, args.repeats)
            rows.append(row)
            orbit_rows.extend(per_orbit)
            print(
                f"{fraction:.2f},{dt},{row['analytical_eccentricity']:.4f},"
                f"{row['analytical_period_s']:.6f},{row['max_relative_energy_error']:.6e},"
                f"{row['max_relative_angular_momentum_error']:.6e},"
                f"{row['minimum_altitude_m']:.3f},{row['maximum_altitude_m']:.3f},"
                f"{row['final_position_error_m']:.3f},{row['median_execution_time_s']:.6f}",
                flush=True,
            )
    comparison_path = args.output_dir / "conservation_analysis.csv"
    energy_path = args.output_dir / "conservation_energy_by_orbit.csv"
    write_csv(comparison_path, rows)
    write_csv(energy_path, orbit_rows)
    print(f"Wrote {len(rows)} comparison rows to {comparison_path}")
    print(f"Wrote {len(orbit_rows)} per-orbit rows to {energy_path}")


if __name__ == "__main__":
    main()
