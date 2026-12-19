"""HTTP adapters for geocoding, routing, elevation, and weather services."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

import requests

from cycloroute.config import (
    MAX_ROUTES,
    NOMINATIM_URL,
    OSM_ROUTING_URL,
    OPEN_METEO_ELEVATION_URL,
    OPEN_METEO_FORECAST_URL,
    OPEN_TOPO_DATA_URL,
    PHOTON_URL,
    REQUEST_TIMEOUT,
    USER_AGENT,
    OSRM_URL,
)
from cycloroute.models import Coordinate, Wind
from cycloroute.paths import get_paths
from cycloroute.security import secure_file


class ServiceError(RuntimeError):
    """An upstream request failed or returned unusable data."""

    def __init__(self, service: str, message: str):
        self.service = service
        self.message = message
        super().__init__(f"{service}: {message}")


def _session_get(url: str, **kwargs: Any) -> requests.Response:
    headers = kwargs.pop("headers", {})
    headers.setdefault("User-Agent", USER_AGENT)
    return requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT, **kwargs)


def _request_json(service: str, url: str, **kwargs: Any) -> dict[str, Any] | list[Any]:
    try:
        response = _session_get(url, **kwargs)
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError) as exc:
        raise ServiceError(service, str(exc)) from exc


def geocode(place: str) -> Coordinate:
    query = place.strip()
    if not query:
        raise ValueError("Enter a place name to search")
    try:
        payload = _request_json("Photon", PHOTON_URL, params={"q": query, "limit": 1})
        features = payload.get("features", []) if isinstance(payload, dict) else []
        if features:
            lon, lat = features[0]["geometry"]["coordinates"][:2]
            return Coordinate(float(lat), float(lon))
    except (ServiceError, KeyError, TypeError, ValueError):
        pass
    try:
        payload = _request_json("Nominatim", NOMINATIM_URL, params={"q": query, "format": "jsonv2", "limit": 1})
        if isinstance(payload, list) and payload:
            return Coordinate(float(payload[0]["lat"]), float(payload[0]["lon"]))
    except (ServiceError, KeyError, TypeError, ValueError) as exc:
        raise ServiceError("Photon / Nominatim", str(exc)) from exc
    raise ServiceError("Photon / Nominatim", f"No results for {query!r}")


def _coordinate(value: Coordinate | tuple[float, float]) -> Coordinate:
    if isinstance(value, Coordinate):
        return value
    return Coordinate(float(value[0]), float(value[1]))


def _route_cache_key(start: Coordinate, end: Coordinate) -> str:
    return f"{start.latitude:.5f},{start.longitude:.5f}:{end.latitude:.5f},{end.longitude:.5f}"


def _read_cache(path: Path) -> dict[str, Any]:
    try:
        secure_file(path)
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, ValueError):
        return {}


def _write_cache(path: Path, cache: dict[str, Any]) -> None:
    secure_file(path, create=True)
    path.write_text(json.dumps(cache, separators=(",", ":")), encoding="utf-8")
    secure_file(path)


def _parse_routes(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict) or payload.get("code") not in ("Ok", None):
        return []
    routes = payload.get("routes", [])
    if not isinstance(routes, list):
        return []
    parsed = []
    for index, item in enumerate(routes[:MAX_ROUTES]):
        if not isinstance(item, dict):
            continue
        geometry = item.get("geometry")
        points = geometry.get("coordinates", []) if isinstance(geometry, dict) else []
        try:
            coordinates = [Coordinate(float(point[1]), float(point[0])) for point in points if len(point) >= 2]
            distance_m = float(item.get("distance", 0.0))
            duration_s = float(item.get("duration", 0.0))
        except (TypeError, ValueError, IndexError):
            continue
        if len(coordinates) < 2:
            continue
        legs = item.get("legs")
        summary = item.get("summary")
        if isinstance(legs, list) and legs and isinstance(legs[0], dict):
            summary = legs[0].get("summary") or summary
        parsed.append({
            "route_id": str(index + 1),
            "name": summary or f"Route {index + 1}",
            "coordinates": coordinates,
            "distance_m": distance_m,
            "duration_s": duration_s,
        })
    return parsed


def get_routes(
    start: Coordinate | tuple[float, float],
    end: Coordinate | tuple[float, float],
    cache_path: Path | None = None,
) -> list[dict[str, Any]]:
    start, end = _coordinate(start), _coordinate(end)
    path = Path(cache_path) if cache_path else get_paths().route_cache
    cache = _read_cache(path)
    key = _route_cache_key(start, end)
    if key in cache:
        routes = _parse_routes(cache[key])
        if routes:
            return routes[:MAX_ROUTES]

    location = f"{start.longitude},{start.latitude};{end.longitude},{end.latitude}"
    errors = []
    for service, base_url in (("OpenStreetMap Routing", OSM_ROUTING_URL), ("OSRM demo", OSRM_URL)):
        try:
            payload = _request_json(
                service,
                f"{base_url}/{location}",
                params={"alternatives": MAX_ROUTES, "overview": "full", "geometries": "geojson", "steps": "false"},
            )
        except ServiceError as exc:
            errors.append(str(exc))
            continue
        routes = _parse_routes(payload)
        if routes:
            cache[key] = payload
            try:
                _write_cache(path, cache)
            except OSError:
                pass
            return routes[:MAX_ROUTES]
        errors.append(f"{service}: no usable routes")
    raise ServiceError("OpenStreetMap Routing / OSRM", "; ".join(errors))


def _batched(values: list[Coordinate], size: int = 100) -> Iterable[list[Coordinate]]:
    for offset in range(0, len(values), size):
        yield values[offset:offset + size]


def get_elevations(coordinates: list[Coordinate]) -> list[float]:
    if not coordinates:
        return []
    elevations: list[float] = []
    for batch in _batched(coordinates):
        latitudes = ",".join(f"{point.latitude:.6f}" for point in batch)
        longitudes = ",".join(f"{point.longitude:.6f}" for point in batch)
        try:
            payload = _request_json("Open-Meteo elevation", OPEN_METEO_ELEVATION_URL,
                                    params={"latitude": latitudes, "longitude": longitudes})
            result = payload.get("elevation") if isinstance(payload, dict) else None
            if isinstance(result, list) and len(result) == len(batch) and all(value is not None for value in result):
                elevations.extend(float(value) for value in result)
                continue
        except ServiceError:
            pass
        locations = "|".join(f"{point.latitude:.6f},{point.longitude:.6f}" for point in batch)
        try:
            payload = _request_json("OpenTopoData", OPEN_TOPO_DATA_URL, params={"locations": locations})
            results = payload.get("results", []) if isinstance(payload, dict) else []
            if len(results) != len(batch) or any(row.get("elevation") is None for row in results):
                raise ValueError("incomplete elevation response")
            elevations.extend(float(row["elevation"]) for row in results)
        except (ServiceError, KeyError, TypeError, ValueError) as exc:
            raise ServiceError("Open-Meteo elevation / OpenTopoData", str(exc)) from exc
    return elevations


def get_wind(coordinate: Coordinate) -> Wind | None:
    try:
        payload = _request_json(
            "Open-Meteo weather", OPEN_METEO_FORECAST_URL,
            params={"latitude": coordinate.latitude, "longitude": coordinate.longitude,
                    "current": "wind_speed_10m,wind_direction_10m", "wind_speed_unit": "ms"},
        )
        current = payload.get("current", {}) if isinstance(payload, dict) else {}
        return Wind(float(current["wind_speed_10m"]), float(current["wind_direction_10m"]))
    except (ServiceError, KeyError, TypeError, ValueError):
        return None