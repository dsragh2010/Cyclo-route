"""Network calls: place search, routing, elevation and wind. No physics, no database, no GUI.

Every function either returns data in a fixed shape or raises an ApiError whose message is
safe to show to the user. The GUI never has to guess what a failure means.
"""

import logging
import time
from collections.abc import Iterator
from typing import Any, cast

import requests

import config
from models import Place, Wind

log = logging.getLogger(__name__)

HEADERS = {"User-Agent": config.USER_AGENT}  # public servers ask for an identifying agent


class ApiError(Exception):
    """Something went wrong talking to a server."""


class NoInternetError(ApiError):
    """The client has no internet connection or the server is unreachable."""


class RateLimitError(ApiError):
    """The server is rate-limiting requests."""


class PlaceNotFoundError(ApiError):
    """No place matched the search query."""


# --------------------------------------------------------------------------- low-level helpers


def _get_json(url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    """GET a URL and return the parsed JSON. Retries briefly on 'busy' answers (429/5xx)."""
    response: requests.Response
    for attempt in range(3):
        try:
            response = requests.get(url, params=params, headers=HEADERS, timeout=config.TIMEOUT_S)
        except requests.exceptions.Timeout as exc:  # checked first: ConnectTimeout is also a ConnectionError
            raise ApiError("The server took too long to answer. Try again in a moment.") from exc
        except requests.exceptions.ConnectionError as exc:
            raise NoInternetError("No internet connection, or the server cannot be reached.") from exc
        except requests.exceptions.RequestException as exc:
            raise ApiError(f"Network problem: {exc}") from exc

        if response.status_code == 200:  # noqa: PLR2004
            try:
                return response.json()  # type: ignore[no-any-return]
            except ValueError as exc:
                raise ApiError("The server sent an answer that could not be read.") from exc
        if response.status_code in (429, 502, 503, 504) and attempt < 2:  # noqa: PLR2004
            time.sleep(config.RETRY_DELAY_S * (attempt + 1))
            continue
        break

    # Loop finished without returning: response holds the last (non-200) answer.
    if response.status_code == 429:  # noqa: PLR2004
        raise RateLimitError("The free data service is rate-limiting requests. Wait a minute and try again.")
    raise ApiError(f"The server answered with an error (HTTP {response.status_code}).")


# --------------------------------------------------------------------------- places


def geocode_location(
    name: str, limit: int = config.GEOCODE_LIMIT, bias: tuple[float, float] | None = None
) -> list[Place]:
    """Search for a place by name using Nominatim."""
    params = {"q": name, "format": "json", "limit": limit}
    if bias:
        lat, lon = bias  # soft preference for results near this point (not a hard filter)
        params["viewbox"] = f"{lon - 1},{lat + 1},{lon + 1},{lat - 1}"
        params["bounded"] = 0
    data = _get_json(config.NOMINATIM_URL, params)
    items: list[Any] = data if isinstance(data, list) else []
    return [
        {
            "display_name": str(item.get("display_name", "")),
            "lat": float(item.get("lat", 0)),
            "lon": float(item.get("lon", 0)),
        }
        for item in items
    ]


def geocode_fuzzy(name: str, limit: int = config.GEOCODE_LIMIT, bias: tuple[float, float] | None = None) -> list[Place]:
    """Search for a place by name using Photon, tolerating typos."""
    params = {"q": name, "limit": limit}
    if bias:
        params["lat"], params["lon"] = bias
    data = _get_json(config.PHOTON_URL, params)
    places: list[Place] = []
    for feature in data.get("features", []):
        coords = feature.get("geometry", {}).get("coordinates", [])
        lon = float(coords[0]) if len(coords) > 0 else 0.0
        lat = float(coords[1]) if len(coords) > 1 else 0.0
        props = feature.get("properties", {})
        parts: list[str] = []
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


def search_places(text: str, limit: int = config.GEOCODE_LIMIT, bias: tuple[float, float] | None = None) -> list[Place]:
    """Search for places, trying fuzzy first then exact as a backup."""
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


# --------------------------------------------------------------------------- routing


def get_route(start_lat: float, start_lon: float, end_lat: float, end_lon: float) -> list[list[float]]:
    """Fetch a cycling route as a list of [lon, lat] points."""
    coords = f"{start_lon},{start_lat};{end_lon},{end_lat}"  # routing servers want lon,lat
    last_error = ApiError("No cycling route found between these two places.")
    for base_url in config.ROUTING_SERVERS:
        try:
            data = _get_json(f"{base_url}/{coords}", {"overview": "full", "geometries": "geojson"})
        except NoInternetError:
            raise
        except ApiError as exc:
            log.warning("Routing server %s failed: %s", base_url, exc)
            last_error = exc
            continue
        if data.get("code") == "Ok" and data.get("routes"):
            coords_list = data["routes"][0]["geometry"]["coordinates"]
            return cast("list[list[float]]", coords_list)
        last_error = ApiError("No cycling route found between these two places.")
    raise last_error


# --------------------------------------------------------------------------- elevation


def get_elevations(points: list[tuple[float, float]]) -> list[float | None]:
    """Fetch elevation in metres for each point, returning None for missing data."""
    try:
        return _elevations_open_meteo(points)
    except NoInternetError:
        raise
    except ApiError as exc:
        log.warning("Open-Meteo elevation failed (%s); trying OpenTopoData", exc)
    return _elevations_open_topo_data(points)


def _batches[T](items: list[T], size: int) -> Iterator[list[T]]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def _elevations_open_meteo(points: list[tuple[float, float]]) -> list[float | None]:
    result = []
    for number, batch in enumerate(_batches(points, config.ELEVATION_BATCH)):
        if number:
            time.sleep(config.ELEVATION_OM_SLEEP_S)  # be polite between batches
        params = {
            "latitude": ",".join(f"{lat:.5f}" for lat, _ in batch),
            "longitude": ",".join(f"{lon:.5f}" for _, lon in batch),
        }
        data = _get_json(config.OPEN_METEO_ELEVATION_URL, params)
        values = data.get("elevation") if isinstance(data, dict) else None
        if not values or len(values) != len(batch):
            raise ApiError("The elevation service returned an unexpected answer.")
        result.extend(values)
    return result


def _elevations_open_topo_data(points: list[tuple[float, float]]) -> list[float | None]:
    result: list[float | None] = []
    for number, batch in enumerate(_batches(points, config.ELEVATION_BATCH)):
        if number:
            time.sleep(config.ELEVATION_OTD_SLEEP_S)  # this service allows one request per second
        locations = "|".join(f"{lat:.5f},{lon:.5f}" for lat, lon in batch)
        data = _get_json(config.OPEN_TOPO_DATA_URL, {"locations": locations})
        results = data.get("results") if isinstance(data, dict) else None
        if not results or len(results) != len(batch):
            raise ApiError("The backup elevation service returned an unexpected answer.")
        result.extend(item.get("elevation") for item in results)
    return result


# --------------------------------------------------------------------------- wind


def get_wind_for_points(points: list[tuple[float, float]]) -> list[Wind]:
    """Fetch current wind speed and direction for each point."""
    result: list[Wind] = []
    for batch in _batches(points, config.WIND_BATCH):
        params = {
            "latitude": ",".join(f"{lat:.4f}" for lat, _ in batch),
            "longitude": ",".join(f"{lon:.4f}" for _, lon in batch),
            "current": "wind_speed_10m,wind_direction_10m",
            "wind_speed_unit": "ms",
        }
        data = _get_json(config.OPEN_METEO_FORECAST_URL, params)
        if isinstance(data, dict):  # one location comes back as an object, several as a list
            data = [data]  # type: ignore[assignment]
        if not isinstance(data, list) or len(data) != len(batch):
            raise ApiError("The weather service returned an unexpected answer.")
        for item in data:
            current = item.get("current") or {}
            speed = current.get("wind_speed_10m")
            direction = current.get("wind_direction_10m")
            if speed is None or direction is None:
                raise ApiError("The weather service did not include wind data.")
            result.append((float(speed), float(direction)))
    return result


def get_wind_data(lat: float, lon: float) -> Wind:
    """Fetch current wind speed and direction at one point."""
    return get_wind_for_points([(lat, lon)])[0]
