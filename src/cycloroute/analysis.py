"""Route chunking, local-report adjustments, and physics aggregation."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, Iterable

from cycloroute import api
from cycloroute.config import CHUNK_LENGTH_M, REPORT_TYPES, ROLLING_RESISTANCE
from cycloroute.models import Chunk, ChunkResult, Coordinate, Report, RouteResult, Wind
from cycloroute.physics import bearing_degrees, chunk_physics, gradient_angle, haversine_distance


def _interpolate(start: Coordinate, end: Coordinate, fraction: float) -> Coordinate:
    return Coordinate(
        start.latitude + (end.latitude - start.latitude) * fraction,
        start.longitude + (end.longitude - start.longitude) * fraction,
    )


def split_route_into_chunks(coordinates: Iterable[Coordinate], chunk_length_m: float = CHUNK_LENGTH_M) -> list[Chunk]:
    points = list(coordinates)
    if chunk_length_m <= 0:
        raise ValueError("chunk_length_m must be positive")
    chunks: list[Chunk] = []
    current_start: Coordinate | None = None
    current_distance = 0.0
    for start, end in zip(points, points[1:]):
        segment_length = haversine_distance(start, end)
        if segment_length <= 0.01:
            continue
        if current_start is None:
            current_start = start
        consumed = 0.0
        while consumed < segment_length:
            remaining = segment_length - consumed
            piece = min(remaining, chunk_length_m - current_distance)
            consumed += piece
            current_distance += piece
            endpoint = _interpolate(start, end, consumed / segment_length)
            if current_distance >= chunk_length_m - 1e-6:
                chunks.append(Chunk(len(chunks) + 1, current_start, endpoint, current_distance))
                current_start = endpoint
                current_distance = 0.0
    if current_start is not None and current_distance > 0.01:
        chunks.append(Chunk(len(chunks) + 1, current_start, points[-1], current_distance))
    if len(chunks) > 1 and chunks[-1].distance_m < chunk_length_m * 0.1:
        tail = chunks.pop()
        previous = chunks[-1]
        previous.end = tail.end
        previous.distance_m += tail.distance_m
    for index, chunk in enumerate(chunks, start=1):
        chunk.index = index
    return chunks


def _report_values(report: Report | dict[str, Any]) -> tuple[float, float, float, str, float]:
    if isinstance(report, Report):
        lat, lon, radius, report_type = report.latitude, report.longitude, report.radius_m, report.report_type
    else:
        lat = float(report["latitude"])
        lon = float(report["longitude"])
        radius = float(report["radius_m"])
        report_type = str(report["report_type"])
    settings = REPORT_TYPES.get(report_type.lower())
    if settings is None:
        return lat, lon, radius, "asphalt", 1.0
    return lat, lon, radius, settings["surface"], settings["speed_factor"]


def _apply_reports(chunk: Chunk, reports: Iterable[Report | dict[str, Any]], base_speed_mps: float) -> None:
    surface = chunk.surface
    speed_factor = 1.0
    for report in reports:
        lat, lon, radius, report_surface, report_speed_factor = _report_values(report)
        report_point = Coordinate(lat, lon)
        if haversine_distance(chunk.midpoint, report_point) <= radius:
            if ROLLING_RESISTANCE.get(report_surface, 0) > ROLLING_RESISTANCE.get(surface, 0):
                surface = report_surface
            speed_factor = min(speed_factor, report_speed_factor)
    chunk.surface = surface
    chunk.speed_mps = base_speed_mps * speed_factor


def analyse_route(
    route: dict[str, Any],
    mass_kg: float = 80.0,
    speed_kmh: float = 20.0,
    reports: Iterable[Report | dict[str, Any]] = (),
    wind: Wind | None = None,
    services: Any = api,
) -> RouteResult:
    coordinates = [point if isinstance(point, Coordinate) else Coordinate(*point[:2]) for point in route.get("coordinates", [])]
    if len(coordinates) < 2:
        raise ValueError("A route must contain at least two coordinates")
    chunks = split_route_into_chunks(coordinates)
    if not chunks:
        raise ValueError("The route has no measurable distance")
    boundaries = [chunks[0].start, *(chunk.end for chunk in chunks)]
    elevations = services.get_elevations(boundaries)
    chunks = [replace(chunk, start=replace(chunk.start, elevation_m=elevations[index]),
                      end=replace(chunk.end, elevation_m=elevations[index + 1]))
              for index, chunk in enumerate(chunks)]
    if wind is None:
        midpoint = coordinates[len(coordinates) // 2]
        wind = services.get_wind(midpoint)
    warnings = []
    if wind is None:
        wind = Wind(0.0, 0.0)
        warnings.append("Wind data unavailable; calm conditions assumed.")
    base_speed = speed_kmh / 3.6
    if mass_kg <= 0 or speed_kmh <= 0:
        raise ValueError("Rider and bike mass and speed must be greater than zero")
    reports = tuple(reports)
    results = []
    for chunk in chunks:
        chunk.elevation_gain_m = (chunk.end.elevation_m or 0.0) - (chunk.start.elevation_m or 0.0)
        chunk.gradient_rad = gradient_angle(chunk.distance_m, chunk.elevation_gain_m)
        _apply_reports(chunk, reports, base_speed)
        bearing = bearing_degrees(chunk.start, chunk.end)
        values = chunk_physics(chunk.distance_m, mass_kg, chunk.speed_mps, chunk.gradient_rad,
                               chunk.surface, bearing, wind.speed_mps, wind.direction_deg)
        results.append(ChunkResult(chunk, *values[:4], *values[4:]))
    return RouteResult(
        route_id=str(route.get("route_id", "1")),
        name=str(route.get("name", "Route")),
        coordinates=coordinates,
        chunks=results,
        total_distance_m=sum(result.chunk.distance_m for result in results),
        total_climb_m=sum(max(0.0, result.chunk.elevation_gain_m) for result in results),
        total_time_s=sum(result.time_s for result in results),
        total_energy_j=sum(result.energy_j for result in results),
        warnings=warnings,
    )


def analyse_alternatives(
    routes: list[dict[str, Any]],
    mass_kg: float = 80.0,
    speed_kmh: float = 20.0,
    reports: Iterable[Report | dict[str, Any]] = (),
    services: Any = api,
) -> list[RouteResult]:
    return [analyse_route(route, mass_kg, speed_kmh, reports, services=services) for route in routes]