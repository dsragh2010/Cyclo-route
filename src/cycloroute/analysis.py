from cycloroute import api
from cycloroute.config import CHUNK_LENGTH_M, REPORT_TYPES, ROLLING_RESISTANCE
from cycloroute.models import Chunk, ChunkResult, Coordinate, Report, RouteResult, Wind
from cycloroute.physics import bearing_degrees, chunk_physics, gradient_angle, haversine_distance


def _interpolate(start, end, fraction):
    return Coordinate(
        start.latitude + (end.latitude - start.latitude) * fraction,
        start.longitude + (end.longitude - start.longitude) * fraction,
    )


def split_route_into_chunks(coordinates, chunk_length_m=CHUNK_LENGTH_M):
    points = list(coordinates)
    if chunk_length_m <= 0:
        raise ValueError("chunk_length_m must be positive")
    chunks = []
    current_start = None
    current_distance = 0.0
    for point_index in range(len(points) - 1):
        start = points[point_index]
        end = points[point_index + 1]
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
    for chunk_number in range(len(chunks)):
        chunks[chunk_number].index = chunk_number + 1
    return chunks


def _report_values(report):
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


def _apply_reports(chunk, reports, base_speed_mps):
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
    route,
    mass_kg=80.0,
    speed_kmh=20.0,
    reports=(),
    wind=None,
    services=api,
):
    if mass_kg <= 0 or speed_kmh <= 0:
        raise ValueError("Rider and bike mass and speed must be greater than zero")

    coordinates = []
    for point in route.get("coordinates", []):
        if isinstance(point, Coordinate):
            coordinates.append(point)
        else:
            coordinates.append(Coordinate(point[0], point[1]))
    if len(coordinates) < 2:
        raise ValueError("A route must contain at least two coordinates")
    chunks = split_route_into_chunks(coordinates)
    if not chunks:
        raise ValueError("The route has no measurable distance")
    boundaries = [chunks[0].start]
    for chunk in chunks:
        boundaries.append(chunk.end)
    elevations = services.get_elevations(boundaries)
    chunks_with_elevation = []
    for index in range(len(chunks)):
        chunk = chunks[index]
        start = Coordinate(chunk.start.latitude, chunk.start.longitude, elevations[index])
        end = Coordinate(chunk.end.latitude, chunk.end.longitude, elevations[index + 1])
        chunks_with_elevation.append(
            Chunk(chunk.index, start, end, chunk.distance_m, chunk.elevation_gain_m,
                  chunk.gradient_rad, chunk.surface, chunk.speed_mps)
        )
    chunks = chunks_with_elevation
    if wind is None:
        midpoint = coordinates[len(coordinates) // 2]
        wind = services.get_wind(midpoint)
    warnings = []
    if wind is None:
        wind = Wind(0.0, 0.0)
        warnings.append("Wind data unavailable; calm conditions assumed.")
    base_speed = speed_kmh / 3.6
    reports = list(reports)
    results = []
    for chunk in chunks:
        chunk.elevation_gain_m = (chunk.end.elevation_m or 0.0) - (chunk.start.elevation_m or 0.0)
        chunk.gradient_rad = gradient_angle(chunk.distance_m, chunk.elevation_gain_m)
        _apply_reports(chunk, reports, base_speed)
        bearing = bearing_degrees(chunk.start, chunk.end)
        values = chunk_physics(
            chunk.distance_m, mass_kg, chunk.speed_mps, chunk.gradient_rad,
            chunk.surface, bearing, wind.speed_mps, wind.direction_deg,
        )
        chunk_result = ChunkResult(
            chunk, values[0], values[1], values[2], values[3],
            values[4], values[5], values[6],
        )
        results.append(chunk_result)
    total_distance = 0.0
    total_climb = 0.0
    total_time = 0.0
    total_energy = 0.0
    for result in results:
        total_distance += result.chunk.distance_m
        total_climb += max(0.0, result.chunk.elevation_gain_m)
        total_time += result.time_s
        total_energy += result.energy_j
    return RouteResult(
        route_id=str(route.get("route_id", "1")),
        name=str(route.get("name", "Route")),
        coordinates=coordinates,
        chunks=results,
        total_distance_m=total_distance,
        total_climb_m=total_climb,
        total_time_s=total_time,
        total_energy_j=total_energy,
        warnings=warnings,
    )


def analyse_alternatives(
    routes,
    mass_kg=80.0,
    speed_kmh=20.0,
    reports=(),
    services=api,
):
    reports = list(reports)
    results = []
    for route in routes:
        result = analyse_route(route, mass_kg, speed_kmh, reports, services=services)
        results.append(result)
    return results