import logging
import time

import requests

from . import config

log = logging.getLogger(__name__)

HEADERS = {"User-Agent": config.USER_AGENT}
MAX_ROUTES = 3


class ApiError(Exception):
    pass


class NoInternetError(ApiError):
    pass


class RateLimitError(ApiError):
    pass


class PlaceNotFoundError(ApiError):
    pass


def _get_json(service, url, params=None):
    """Get JSON and retry if a server is temporarily busy."""
    attempt = 0
    while True:
        try:
            response = requests.get(url, params=params, headers=HEADERS, timeout=config.TIMEOUT_S)
        except requests.exceptions.Timeout as exc:
            raise ApiError(f"{service} took too long to answer. Try again in a moment.") from exc
        except requests.exceptions.ConnectionError as exc:
            raise NoInternetError(f"Cannot reach {service}. Check your internet connection.") from exc
        except requests.exceptions.RequestException as exc:
            raise ApiError(f"{service}: network problem ({exc}).") from exc

        if response.status_code == 200:
            try:
                return response.json()
            except ValueError as exc:
                raise ApiError(f"{service} sent an answer that could not be read.") from exc

        if response.status_code in (429, 502, 503, 504) and attempt < 2:
            time.sleep(config.RETRY_DELAY_S * (attempt + 1))
            attempt += 1
            continue

        if response.status_code == 429:
            raise RateLimitError(f"{service}: rate limit reached (too many requests).")
        raise ApiError(f"{service} answered with an error (HTTP {response.status_code}).")


def geocode_location(name, limit=config.GEOCODE_LIMIT, bias=None):
    params = {"q": name, "format": "json", "limit": limit}
    if bias:
        lat, lon = bias
        params["viewbox"] = f"{lon - 1},{lat + 1},{lon + 1},{lat - 1}"
        params["bounded"] = 0
    data = _get_json(config.SERVICE_NOMINATIM, config.NOMINATIM_URL, params)
    items = data if isinstance(data, list) else []
    places = []
    for item in items:
        try:
            lat = float(item["lat"])
            lon = float(item["lon"])
        except (KeyError, TypeError, ValueError):
            continue
        places.append({"display_name": str(item.get("display_name", "")), "lat": lat, "lon": lon})
    return places


def geocode_fuzzy(name, limit=config.GEOCODE_LIMIT, bias=None):
    params = {"q": name, "limit": limit}
    if bias:
        params["lat"], params["lon"] = bias
    data = _get_json(config.SERVICE_PHOTON, config.PHOTON_URL, params)
    places = []
    for feature in data.get("features", []):
        coords = feature.get("geometry", {}).get("coordinates", [])
        try:
            lon = float(coords[0])
            lat = float(coords[1])
        except (IndexError, TypeError, ValueError):
            continue
        props = feature.get("properties", {})
        parts = []
        for key in ("name", "street", "district", "city", "county", "state", "country"):
            value = props.get(key)
            if value and str(value) not in parts:
                parts.append(str(value))
        places.append(
            {
                "display_name": ", ".join(parts) or f"{lat:.4f}, {lon:.4f}",
                "lat": lat,
                "lon": lon,
            }
        )
    return places


def search_places(text, limit=config.GEOCODE_LIMIT, bias=None):
    places = []
    try:
        places = geocode_fuzzy(text, limit, bias)
    except NoInternetError:
        raise
    except ApiError as exc:
        log.warning("Fuzzy search failed (%s); trying the exact search", exc)
    if not places:
        places = geocode_location(text, limit, bias)
    if not places:
        raise PlaceNotFoundError(f"No place found for '{text}'. Check the spelling or add the town name.")
    return places


def get_routes(start_lat, start_lon, end_lat, end_lon):
    """Get up to MAX_ROUTES cycling routes in the order the server returns them."""
    coords = f"{start_lon},{start_lat};{end_lon},{end_lat}"
    last_error = ApiError("No cycling route found between these two places.")
    for base_url in config.ROUTING_SERVERS:
        try:
            data = _get_json(
                config.SERVICE_ROUTING,
                f"{base_url}/{coords}",
                {"overview": "full", "geometries": "geojson", "alternatives": MAX_ROUTES},
            )
        except NoInternetError:
            raise
        except ApiError as exc:
            log.warning("Routing server %s failed: %s", base_url, exc)
            last_error = exc
            continue
        if data.get("code") == "Ok" and data.get("routes"):
            alternatives = []
            seen = set()
            for route in data["routes"][:MAX_ROUTES]:
                try:
                    coordinates = route["geometry"]["coordinates"]
                    key = tuple(tuple(point) for point in coordinates)
                    if not coordinates or key in seen:
                        continue
                except (KeyError, TypeError):
                    continue
                seen.add(key)
                alternatives.append(coordinates)
            if alternatives:
                return alternatives
        last_error = ApiError("No cycling route found between these two places.")
    raise last_error


def get_route(start_lat, start_lon, end_lat, end_lon):
    """Return route coordinates as [longitude, latitude] pairs."""
    coords = f"{start_lon},{start_lat};{end_lon},{end_lat}"
    last_error = ApiError("No cycling route found between these two places.")
    for base_url in config.ROUTING_SERVERS:
        try:
            data = _get_json(
                config.SERVICE_ROUTING, f"{base_url}/{coords}", {"overview": "full", "geometries": "geojson"}
            )
        except NoInternetError:
            raise
        except ApiError as exc:
            log.warning("Routing server %s failed: %s", base_url, exc)
            last_error = exc
            continue
        if data.get("code") == "Ok" and data.get("routes"):
            coords_list = data["routes"][0]["geometry"]["coordinates"]
            return coords_list
        last_error = ApiError("No cycling route found between these two places.")
    raise last_error


def get_elevations(points):
    """Fetch elevation samples, falling back to OpenTopoData if needed."""
    try:
        return _elevations_open_meteo(points)
    except NoInternetError:
        raise
    except ApiError as first_error:
        log.warning("Open-Meteo elevation failed (%s); trying OpenTopoData", first_error)
        try:
            return _elevations_open_topo_data(points)
        except NoInternetError:
            raise
        except ApiError as second_error:
            raise _both_elevation_failed(first_error, second_error) from second_error


def _both_elevation_failed(first, second):
    message = f"Elevation data could not be loaded. {first} {second}"
    if isinstance(first, RateLimitError) and isinstance(second, RateLimitError):
        return RateLimitError(message)
    return ApiError(message)


def _batches(items, size):
    """Yield batches small enough for the APIs to accept."""
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _elevations_open_meteo(points):
    result = []
    for number, batch in enumerate(_batches(points, config.ELEVATION_BATCH)):
        if number:
            time.sleep(config.ELEVATION_OM_SLEEP_S)
        params = {
            "latitude": ",".join(f"{lat:.5f}" for lat, _ in batch),
            "longitude": ",".join(f"{lon:.5f}" for _, lon in batch),
        }
        data = _get_json(config.SERVICE_ELEVATION, config.OPEN_METEO_ELEVATION_URL, params)
        values = data.get("elevation") if isinstance(data, dict) else None
        if not values or len(values) != len(batch):
            raise ApiError(f"{config.SERVICE_ELEVATION} returned an unexpected answer.")
        result.extend(values)
    return result


def _elevations_open_topo_data(points):
    result: list[float | None] = []
    for number, batch in enumerate(_batches(points, config.ELEVATION_BATCH)):
        if number:
            time.sleep(config.ELEVATION_OTD_SLEEP_S)
        locations = "|".join(f"{lat:.5f},{lon:.5f}" for lat, lon in batch)
        data = _get_json(config.SERVICE_ELEVATION_BACKUP, config.OPEN_TOPO_DATA_URL, {"locations": locations})
        results = data.get("results") if isinstance(data, dict) else None
        if not results or len(results) != len(batch):
            raise ApiError(f"{config.SERVICE_ELEVATION_BACKUP} returned an unexpected answer.")
        result.extend(item.get("elevation") for item in results)
    return result


def get_wind_for_points(points):
    result = []
    for batch in _batches(points, config.WIND_BATCH):
        params = {
            "latitude": ",".join(f"{lat:.4f}" for lat, _ in batch),
            "longitude": ",".join(f"{lon:.4f}" for _, lon in batch),
            "current": "wind_speed_10m,wind_direction_10m",
            "wind_speed_unit": "ms",
        }
        data = _get_json(config.SERVICE_WEATHER, config.OPEN_METEO_FORECAST_URL, params)
        if isinstance(data, dict):
            data = [data]
        if not isinstance(data, list) or len(data) != len(batch):
            raise ApiError(f"{config.SERVICE_WEATHER} returned an unexpected answer.")
        for item in data:
            current = item.get("current") or {}
            speed = current.get("wind_speed_10m")
            direction = current.get("wind_direction_10m")
            if speed is None or direction is None:
                raise ApiError(f"{config.SERVICE_WEATHER} did not include wind data.")
            result.append((float(speed), float(direction)))
    return result


def get_wind_data(lat, lon):
    return get_wind_for_points([(lat, lon)])[0]
