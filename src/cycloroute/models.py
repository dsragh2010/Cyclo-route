"""Typed data objects shared across the application layers."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone


@dataclass(frozen=True)
class Coordinate:
    latitude: float
    longitude: float
    elevation_m: float | None = None


@dataclass
class Chunk:
    index: int
    start: Coordinate
    end: Coordinate
    distance_m: float
    elevation_gain_m: float = 0.0
    gradient_rad: float = 0.0
    surface: str = "asphalt"
    speed_mps: float = 5.0

    @property
    def midpoint(self) -> Coordinate:
        return Coordinate(
            (self.start.latitude + self.end.latitude) / 2,
            (self.start.longitude + self.end.longitude) / 2,
        )


@dataclass(frozen=True)
class Wind:
    speed_mps: float
    direction_deg: float


@dataclass
class ChunkResult:
    chunk: Chunk
    gravity_force_n: float
    rolling_force_n: float
    aerodynamic_force_n: float
    pedal_force_n: float
    time_s: float
    energy_j: float
    power_w: float


@dataclass
class RouteResult:
    route_id: str
    name: str
    coordinates: list[Coordinate]
    chunks: list[ChunkResult] = field(default_factory=list)
    total_distance_m: float = 0.0
    total_climb_m: float = 0.0
    total_time_s: float = 0.0
    total_energy_j: float = 0.0
    ranking_score: float = 0.0
    explanation: str = ""
    warnings: list[str] = field(default_factory=list)


@dataclass
class Report:
    report_id: int | None
    latitude: float
    longitude: float
    radius_m: float
    report_type: str
    notes: str = ""
    created_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())