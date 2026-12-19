import json
import sqlite3
from pathlib import Path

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
    def __init__(self, service, message):
        self.service = service
        self.message = message
        super().__init__(f"{service}: {message}")


def _session_get(url, **kwargs):
    headers = kwargs.pop("headers", {})
    headers.setdefault("User-Agent", USER_AGENT)
    return requests.get(url, headers=headers, timeout=REQUEST_TIMEOUT, **kwargs)


def _request_json(service, url, **kwargs):
    try:
        response = _session_get(url, **kwargs)
        response.raise_for_status()
        return response.json()
    except (requests.RequestException, ValueError) as exc:
        raise ServiceError(service, str(exc)) from exc


def geocode(place):
    query = place.strip()
    if not query:
        raise ValueError("Enter a place name to search")
    try:
        payload = _request_json("Photon", PHOTON_URL, params={"q": query, "limit": 1})
        features = []
        if isinstance(payload, dict):
            features = payload.get("features", [])
        if features:
            lon, lat = features[0]["geometry"]["coordinates"][:2]
            return Coordinate(float(lat), float(lon))
    except (ServiceError, KeyError, TypeError, ValueError):
        pass
    try:
        payload = _request_json("Nominatim", NOMINATIM_URL, params={"q": query, "format": "jsonv2", "limit": 1})
        if isinstance(payload, list) and len(payload) > 0:
            first_result = payload[0]
            return Coordinate(float(first_result["lat"]), float(first_result["lon"]))
    except (ServiceError, KeyError, TypeError, ValueError) as exc:
        raise ServiceError("Photon / Nominatim", str(exc)) from exc
    raise ServiceError("Photon / Nominatim", f"No results for {query!r}")


def search_places(text, limit=5):
    query = text.strip()
    if not query:
        raise ValueError("Enter a place name to search")
    if limit <= 0:
        raise ValueError("limit must be positive")

    photon_error = None
    try:
        payload = _request_json("Photon", PHOTON_URL, params={"q": query, "limit": limit})
    except ServiceError as exc:
        photon_error = exc
        payload = None

    places = []
    labels = set()
    features = []
    if isinstance(payload, dict):
        features = payload.get("features", [])
    if isinstance(features, list):
        for feature in features:
            try:
                properties = feature.get("properties", {})
                coordinates = feature["geometry"]["coordinates"]
                label_parts = []
                for part_name in ("name", "city", "state", "country"):
                    part = properties.get(part_name)
                    if part and part not in label_parts:
                        label_parts.append(str(part))
                label = ", ".join(label_parts)
                if not label or label in labels:
                    continue
                longitude, latitude = coordinates[:2]
                place = (label, Coordinate(float(latitude), float(longitude)))
                places.append(place)
                labels.add(label)
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
    if places:
        return places[:limit]

    nominatim_error = None
    try:
        payload = _request_json(
            "Nominatim",
            NOMINATIM_URL,
            params={"q": query, "format": "jsonv2", "limit": limit},
        )
    except ServiceError as exc:
        nominatim_error = exc
        payload = None

    places = []
    labels = set()
    if isinstance(payload, list):
        for item in payload:
            try:
                label = item.get("display_name", "").strip()
                if not label or label in labels:
                    continue
                coordinate = Coordinate(float(item["lat"]), float(item["lon"]))
                places.append((label, coordinate))
                labels.add(label)
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
    if places:
        return places[:limit]

    if nominatim_error is not None:
        if photon_error is not None:
            raise ServiceError("Photon / Nominatim", f"{photon_error}; {nominatim_error}")
        raise ServiceError("Photon / Nominatim", str(nominatim_error))
    return []


def _coordinate(value):
    if isinstance(value, Coordinate):
        return value
    return Coordinate(float(value[0]), float(value[1]))


def _route_cache_key(start, end):
    return f"{start.latitude:.5f},{start.longitude:.5f}:{end.latitude:.5f},{end.longitude:.5f}"


def _open_cache(path):
    secure_file(path, create=True)
    connection = sqlite3.connect(path, timeout=10)
    connection.execute(
        "CREATE TABLE IF NOT EXISTS route_cache (cache_key TEXT PRIMARY KEY, payload TEXT NOT NULL)"
    )
    return connection


def _read_cache(path, key):
    try:
        connection = _open_cache(path)
        try:
            row = connection.execute(
                "SELECT payload FROM route_cache WHERE cache_key = ?", (key,)
            ).fetchone()
        finally:
            connection.close()
        secure_file(path)
        if row is None:
            return None
        return json.loads(row[0])
    except (OSError, ValueError, sqlite3.Error):
        return None


def _write_cache(path, key, payload):
    connection = _open_cache(path)
    try:
        with connection:
            connection.execute(
                "INSERT OR REPLACE INTO route_cache (cache_key, payload) VALUES (?, ?)",
                (key, json.dumps(payload, separators=(",", ":"))),
            )
    finally:
        connection.close()
    secure_file(path)


def _parse_routes(payload):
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
        points = []
        if isinstance(geometry, dict):
            points = geometry.get("coordinates", [])
        try:
            coordinates = []
            for point in points:
                if len(point) >= 2:
                    coordinates.append(Coordinate(float(point[1]), float(point[0])))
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
        route = {
            "route_id": str(index + 1),
            "name": summary or f"Route {index + 1}",
            "coordinates": coordinates,
            "distance_m": distance_m,
            "duration_s": duration_s,
        }
        parsed.append(route)
    return parsed


def get_routes(
    start,
    end,
    cache_path=None,
):
    start, end = _coordinate(start), _coordinate(end)
    if cache_path:
        path = Path(cache_path)
    else:
        path = get_paths().route_cache
    key = _route_cache_key(start, end)
    cached_payload = _read_cache(path, key)
    if cached_payload is not None:
        routes = _parse_routes(cached_payload)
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
            try:
                _write_cache(path, key, payload)
            except (OSError, sqlite3.Error):
                pass
            return routes[:MAX_ROUTES]
        errors.append(f"{service}: no usable routes")
    raise ServiceError("OpenStreetMap Routing / OSRM", "; ".join(errors))


def get_elevations(coordinates):
    if not coordinates:
        return []
    elevations = []
    batch_size = 100
    for offset in range(0, len(coordinates), batch_size):
        batch = coordinates[offset:offset + batch_size]
        latitude_values = []
        longitude_values = []
        for point in batch:
            latitude_values.append(f"{point.latitude:.6f}")
            longitude_values.append(f"{point.longitude:.6f}")
        latitudes = ",".join(latitude_values)
        longitudes = ",".join(longitude_values)
        try:
            payload = _request_json("Open-Meteo elevation", OPEN_METEO_ELEVATION_URL,
                                    params={"latitude": latitudes, "longitude": longitudes})
            result = None
            if isinstance(payload, dict):
                result = payload.get("elevation")
            complete = isinstance(result, list) and len(result) == len(batch)
            if complete:
                for value in result:
                    if value is None:
                        complete = False
                        break
            if complete:
                for value in result:
                    elevations.append(float(value))
                continue
        except ServiceError:
            pass
        location_values = []
        for point in batch:
            location_values.append(f"{point.latitude:.6f},{point.longitude:.6f}")
        locations = "|".join(location_values)
        try:
            payload = _request_json("OpenTopoData", OPEN_TOPO_DATA_URL, params={"locations": locations})
            results = []
            if isinstance(payload, dict):
                results = payload.get("results", [])
            complete = len(results) == len(batch)
            if complete:
                for row in results:
                    if row.get("elevation") is None:
                        complete = False
                        break
            if not complete:
                raise ValueError("incomplete elevation response")
            for row in results:
                elevations.append(float(row["elevation"]))
        except (ServiceError, KeyError, TypeError, ValueError) as exc:
            raise ServiceError("Open-Meteo elevation / OpenTopoData", str(exc)) from exc
    return elevations


def get_wind(coordinate):
    try:
        payload = _request_json(
            "Open-Meteo weather", OPEN_METEO_FORECAST_URL,
            params={"latitude": coordinate.latitude, "longitude": coordinate.longitude,
                    "current": "wind_speed_10m,wind_direction_10m", "wind_speed_unit": "ms"},
        )
        current = {}
        if isinstance(payload, dict):
            current = payload.get("current", {})
        return Wind(float(current["wind_speed_10m"]), float(current["wind_direction_10m"]))
    except (ServiceError, KeyError, TypeError, ValueError):
        return None