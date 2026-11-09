"""Shared type aliases and TypedDicts for the CycloRoute analysis pipeline."""

from collections.abc import Callable
from typing import Any

from typing_extensions import TypedDict

Point = tuple[float, float]
Wind = tuple[float, float]
Chunk = dict[str, Any]
ProgressCallback = Callable[[str], None]


class Place(TypedDict):
    """A geocoded place with a display name and coordinates."""

    display_name: str
    lat: float
    lon: float


class LogRow(TypedDict):
    """One row of segment log data for a single chunk."""

    route_id: int
    chunk_index: int
    length: float
    gradient: float
    surface: str
    wind_speed: float
    wind_direction: float
    rider_mass: float
    v_bike: float
    force_gravity: float
    force_rolling: float
    force_aero: float
    power: float
    time_s: float


class Totals(TypedDict):
    """Aggregated totals for one analysis run."""

    distance_m: float
    energy_j: float
    time_s: float
    avg_power_w: float
    climb_m: float


class AnalysisResult(TypedDict):
    """The full result of one route analysis."""

    start: Place
    end: Place
    route_id: int | None
    run_at: str | None
    chunks: list[Chunk]
    totals: Totals
    profile: list[tuple[float, float]]
    warnings: list[str]
