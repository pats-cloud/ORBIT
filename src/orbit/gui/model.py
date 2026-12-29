"""GUI-independent mission, playback, camera, and telemetry calculations.

The physics engine owns every trajectory sample. This module only selects
samples, evaluates intermediate states, and converts units for the interface.
"""

from bisect import bisect_right
from dataclasses import dataclass
from math import hypot, isclose, isfinite, pi, sqrt, ulp

from orbit.collision import SimulationResult, simulate_until_impact
from orbit.diagnostics import (
    orbital_eccentricity, relative_conservation_error, semi_major_axis,
    specific_angular_momentum, total_specific_energy,
)
from orbit.dynamics import gravitational_acceleration
from orbit.integrator import velocity_verlet_step
from orbit.physics import EARTH_MU_M3_S2, EARTH_RADIUS_M, circular_speed
from orbit.state import SatelliteState

MISSION_DURATION_S = 12_000.0
PLAYBACK_SPEEDS = (1, 10, 50, 100, 500, 1000)


def finite_number(value: float, name: str) -> float:
    """Reject booleans, nonnumbers, NaN, and infinity with useful messages."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number")
    try:
        result = float(value)
    except OverflowError as error:
        raise ValueError(f"{name} must be finite") from error
    if not isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


@dataclass(frozen=True)
class MissionConfig:
    """User inputs; km and km/s are converted to SI at the engine boundary.

    These desktop limits bound calculation time and memory, not the engine.
    Every mission has a 12,000-second horizon, or ends at first Earth contact.
    """

    altitude_km: float
    velocity_km_s: float
    dt: float = 1.0

    def __post_init__(self) -> None:
        for name, low, high in (
            ("altitude_km", 0, 100_000), ("velocity_km_s", 0, 30), ("dt", 0.1, 60),
        ):
            value = finite_number(getattr(self, name), name)
            if not low <= value <= high:
                raise ValueError(f"{name} must be between {low} and {high}")

    def initial_state(self) -> SatelliteState:
        return SatelliteState(EARTH_RADIUS_M + self.altitude_km * 1000,
                              0.0, 0.0, self.velocity_km_s * 1000)


@dataclass(frozen=True)
class Scenario:
    name: str
    speed_fraction: float
    description: str

    def configuration(self, dt: float = 1.0) -> MissionConfig:
        speed = circular_speed(EARTH_RADIUS_M + 800_000) * self.speed_fraction
        return MissionConfig(800.0, speed / 1000, dt)


SCENARIOS = (
    Scenario("Circular Orbit", 1.00, "A balanced, nearly constant-altitude orbit."),
    Scenario("Low Elliptical Orbit", 0.98, "800 km is the initial apogee; Earth is cleared."),
    Scenario("High Elliptical Orbit", 1.10, "800 km is the initial perigee; the orbit expands."),
    Scenario("Earth Impact", 0.95, "The predicted path meets Earth's surface."),
    Scenario("Radial Free Fall", 0.00, "No tangential velocity; fall directly toward Earth."),
)


def configurations_match(first: MissionConfig, second: MissionConfig) -> bool:
    """Compare full input values, allowing only floating-point roundoff.

    Display rounding is deliberately excluded. Timestep is a mission input too.
    """
    return all(isclose(getattr(first, name), getattr(second, name),
                       rel_tol=1e-12, abs_tol=1e-12)
               for name in ("altitude_km", "velocity_km_s", "dt"))


def matching_scenario(config: MissionConfig) -> int | None:
    """Return a matching complete preset, or None for a custom configuration."""
    for index, scenario in enumerate(SCENARIOS):
        if configurations_match(config, scenario.configuration()):
            return index
    return None


def configuration_name(config: MissionConfig) -> str:
    index = matching_scenario(config)
    return "Custom configuration" if index is None else SCENARIOS[index].name


class Trajectory:
    """An immutable engine result with a timestamp index for fast sampling."""

    def __init__(self, result: SimulationResult, config: MissionConfig):
        self.result = result
        self.config = config
        self.times = tuple(time for time, _ in result.states)
        self.duration = self.times[-1]
        self.initial = result.states[0][1]
        self.initial_energy = total_specific_energy(self.initial)

    @classmethod
    def calculate(cls, config: MissionConfig) -> "Trajectory":
        result = simulate_until_impact(config.initial_state(), MISSION_DURATION_S, config.dt)
        return cls(result, config)

    def state_at(self, time: float) -> SatelliteState:
        """Evaluate the same quadratic position curve used by impact detection.

        A partial Verlet step from the preceding sample provides smooth
        position and a matching velocity estimate. A straight chord could cut
        through Earth near a grazing pass. Exact timestamps return the stored
        states, including the refined incoming impact state. No extrapolation.
        """
        time = min(self.duration, max(0.0, finite_number(time, "time")))
        index = bisect_right(self.times, time) - 1
        sample_time, state = self.result.states[index]
        if time == sample_time:
            return state
        return velocity_verlet_step(state, time - sample_time)


class Playback:
    """Wall-clock playback; changing speed never changes the physics step."""

    def __init__(self, trajectory: Trajectory):
        self.trajectory = trajectory
        self.time = 0.0
        self.speed = 100
        self.playing = False

    @property
    def ended(self) -> bool:
        return self.time >= self.trajectory.duration

    @property
    def status(self) -> str:
        if self.ended:
            if self.trajectory.result.impact_time is not None:
                return "EARTH IMPACT"
            return "MISSION COMPLETE"
        return "RUNNING" if self.playing else "PAUSED"

    def set_speed(self, speed: int) -> None:
        if isinstance(speed, bool) or speed not in PLAYBACK_SPEEDS:
            raise ValueError("Select a supported playback speed")
        self.speed = speed

    def play(self) -> None:
        self.playing = not self.ended

    def pause(self) -> None:
        self.playing = False

    def seek(self, time: float) -> None:
        self.time = min(self.trajectory.duration, max(0.0, finite_number(time, "time")))
        if self.ended:
            self.pause()

    def restart(self) -> None:
        self.pause()
        self.time = 0.0

    def advance(self, wall_seconds: float) -> None:
        wall_seconds = finite_number(wall_seconds, "elapsed wall time")
        if wall_seconds < 0:
            raise ValueError("elapsed wall time cannot be negative")
        if self.playing:
            self.seek(self.time + wall_seconds * self.speed)

    def step(self) -> None:
        """Pause and move to the next stored physics sample (including impact)."""
        self.pause()
        times = self.trajectory.times
        index = bisect_right(times, self.time)
        # A fractional timestep can store e.g. 12 * 0.1 one float above
        # a seek to 1.2 s. Skip this duplicate, but never skip final contact.
        if index + 1 < len(times) and times[index] - self.time <= ulp(self.time):
            index += 1
        if index < len(times):
            self.seek(times[index])


@dataclass(frozen=True)
class Camera:
    """Equal pixels per meter on both axes; screen y points downward."""

    width: float
    height: float
    extent_m: float
    zoom: float = 1.0

    def __post_init__(self) -> None:
        for name in ("width", "height", "extent_m", "zoom"):
            if finite_number(getattr(self, name), name) <= 0:
                raise ValueError(f"{name} must be positive")

    @property
    def scale(self) -> float:
        return 0.42 * min(self.width, self.height) / self.extent_m * self.zoom

    def to_screen(self, x: float, y: float) -> tuple[float, float]:
        return self.width / 2 + x * self.scale, self.height / 2 - y * self.scale

    def to_world(self, x: float, y: float) -> tuple[float, float]:
        return (x - self.width / 2) / self.scale, (self.height / 2 - y) / self.scale


@dataclass(frozen=True)
class Telemetry:
    altitude_km: float
    speed_km_s: float
    acceleration_m_s2: float
    period_minutes: float | None
    eccentricity: float
    energy_j_kg: float
    angular_momentum_m2_s: float
    relative_energy_error: float | None


def telemetry(state: SatelliteState, initial_energy: float) -> Telemetry:
    """Use exactly the same state as the renderer, with explicit display units."""
    axis = semi_major_axis(state)
    period = None if axis is None else 2 * pi * sqrt(axis**3 / EARTH_MU_M3_S2) / 60
    energy = total_specific_energy(state)
    return Telemetry(
        state.altitude() / 1000, state.speed() / 1000,
        hypot(*gravitational_acceleration(state.x, state.y)), period,
        orbital_eccentricity(state), energy, specific_angular_momentum(state),
        relative_conservation_error(energy, initial_energy),
    )


def apsides(state: SatelliteState) -> tuple[tuple[str, float, float], ...]:
    """Analytical reference markers, omitted for circles, radial/unbound paths.

    Perigees inside Earth are omitted. These markers do not generate the path.
    They describe the initial osculating ellipse, not observed ground locations.
    """
    axis = semi_major_axis(state)
    eccentricity = orbital_eccentricity(state)
    if axis is None or eccentricity < 1e-7:
        return ()
    h = specific_angular_momentum(state)
    ex = (state.vy * h / EARTH_MU_M3_S2 - state.x / state.radius()) / eccentricity
    ey = (-state.vx * h / EARTH_MU_M3_S2 - state.y / state.radius()) / eccentricity
    markers = []
    for name, radius, direction in (("PERIGEE", axis * (1 - eccentricity), 1),
                                    ("APOGEE", axis * (1 + eccentricity), -1)):
        if radius >= EARTH_RADIUS_M:
            markers.append((name, direction * radius * ex, direction * radius * ey))
    return tuple(markers)


def mission_time(seconds: float) -> str:
    """Human-readable mission clock; never wrap after 24 hours."""
    # Round once before splitting so 59.99 seconds carries into the next minute.
    whole_seconds, tenths = divmod(round(max(0, seconds) * 10), 10)
    hours, remainder = divmod(whole_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}.{tenths}"
