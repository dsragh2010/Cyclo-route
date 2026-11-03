"""Network calls: place search, routing, elevation and wind. No physics, no database, no GUI.

Every function either returns data in a fixed shape or raises an ApiError whose message is
safe to show to the user. The GUI never has to guess what a failure means.
"""

import logging
import time

import requests

log = logging.getLogger(__name__)

HEADERS = {"User-Agent": "CycloRoute/1.0 (student project)"}  # public servers ask for an identifying agent
TIMEOUT_S = 20
RETRY_DELAY_S = 2  # waits 2 s, then 4 s, between retries

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
PHOTON_URL = "https://photon.komoot.io/api/"
# The first server really routes for bicycles; the second is a fallback (its demo data is car-oriented).
ROUTING_SERVERS = [
    "https://routing.openstreetmap.de/routed-bike/route/v1/driving",
    "https://router.project-osrm.org/route/v1/bicycle",
]
OPEN_METEO_ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"
OPEN_TOPO_DATA_URL = "https://api.opentopodata.org/v1/srtm90m"
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

ELEVATION_BATCH = 100  # both elevation services accept at most 100 points per request
WIND_BATCH = 50


class ApiError(Exception):
    """Something went wrong talking to a server. str(error) is a message for the user."""


class NoInternetError(ApiError):
    pass


class RateLimitError(ApiError):
    pass


class PlaceNotFoundError(ApiError):
    pass


# --------------------------------------------------------------------------- low-level helpers

def _get_json(url: str, params: dict | None = None):
    """GET a URL and return the parsed JSON. Retries briefly on 'busy' answers (429/5xx)."""
    response = None
    for attempt in range(3):
        try:
            response = requests.get(url, params=params, headers=HEADERS, timeout=TIMEOUT_S)
        except requests.exceptions.Timeout as exc:  # checked first: ConnectTimeout is also a ConnectionError
            raise ApiError("The server took too long to answer. Try again in a moment.") from exc
        except requests.exceptions.ConnectionError as exc:
            raise NoInternetError("No internet connection, or the server cannot be reached.") from exc
        except requests.exceptions.RequestException as exc:
            raise ApiError(f"Network problem: {exc}") from exc

        if response.status_code == 200:
            try:
                return response.json()
            except ValueError as exc:
                raise ApiError("The server sent an answer that could not be read.") from exc
        if response.status_code in (429, 502, 503, 504) and attempt < 2:
            time.sleep(RETRY_DELAY_S * (attempt + 1))
            continue
        break

    if response.status_code == 429:
        raise RateLimitError("The free data service is rate-limiting requests. Wait a minute and try again.")
    raise ApiError(f"The server answered with an error (HTTP {response.status_code}).")


# --------------------------------------------------------------------------- places

def geocode_location(name: str, limit: int = 5, bias: tuple | None = None) -> list[dict]:
    """Exact place search (Nominatim). Returns [{'display_name', 'lat', 'lon'}, ...]."""
    params = {"q": name, "format": "json", "limit": limit}
    if bias:
        lat, lon = bias  # soft preference for results near this point (not a hard filter)
        params["viewbox"] = f"{lon - 1},{lat + 1},{lon + 1},{lat - 1}"
        params["bounded"] = 0
    data = _get_json(NOMINATIM_URL, params)
    places = []
    for item in data:
        places.append({
            "display_name": item["display_name"],
            "lat": float(item["lat"]),
            "lon": float(item["lon"]),
        })
    return places


def geocode_fuzzy(name: str, limit: int = 5, bias: tuple | None = None) -> list[dict]:
    """Typo-tolerant place search (Photon). Same return shape as geocode_location."""
    params = {"q": name, "limit": limit}
    if bias:
        params["lat"], params["lon"] = bias
    data = _get_json(PHOTON_URL, params)
    places = []
    for feature in data.get("features", []):
        lon, lat = feature["geometry"]["coordinates"]  # GeoJSON order is lon, lat
        props = feature.get("properties", {})
        parts = []
        for key in ("name", "street", "district", "city", "county", "state", "country"):
            value = props.get(key)
            if value and value not in parts:
                parts.append(value)
        places.append({
            "display_name": ", ".join(parts) or f"{lat:.4f}, {lon:.4f}",
            "lat": float(lat),
            "lon": float(lon),
        })
    return places


def search_places(text: str, limit: int = 5, bias: tuple | None = None) -> list[dict]:
    """Find candidates for what the user typed: fuzzy search first, exact search as a backup."""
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

def get_route(start_lat: float, start_lon: float, end_lat: float, end_lon: float) -> list:
    """Cycling route as a list of [lon, lat] points. Tries each routing server in turn."""
    coords = f"{start_lon},{start_lat};{end_lon},{end_lat}"  # routing servers want lon,lat
    last_error = ApiError("No cycling route found between these two places.")
    for base_url in ROUTING_SERVERS:
        try:
            data = _get_json(f"{base_url}/{coords}", {"overview": "full", "geometries": "geojson"})
        except NoInternetError:
            raise
        except ApiError as exc:
            log.warning("Routing server %s failed: %s", base_url, exc)
            last_error = exc
            continue
        if data.get("code") == "Ok" and data.get("routes"):
            return data["routes"][0]["geometry"]["coordinates"]
        last_error = ApiError("No cycling route found between these two places.")
    raise last_error


# --------------------------------------------------------------------------- elevation

def get_elevations(points: list) -> list:
    """Elevation in metres for each (lat, lon) point, in the same order as the input.

    A value can be None if the service has no data for that point.
    """
    try:
        return _elevations_open_meteo(points)
    except NoInternetError:
        raise
    except ApiError as exc:
        log.warning("Open-Meteo elevation failed (%s); trying OpenTopoData", exc)
    return _elevations_open_topo_data(points)


def _batches(items: list, size: int):
    for start in range(0, len(items), size):
        yield items[start:start + size]


def _elevations_open_meteo(points: list) -> list:
    result = []
    for number, batch in enumerate(_batches(points, ELEVATION_BATCH)):
        if number:
            time.sleep(0.3)  # be polite between batches
        params = {
            "latitude": ",".join(f"{lat:.5f}" for lat, _ in batch),
            "longitude": ",".join(f"{lon:.5f}" for _, lon in batch),
        }
        data = _get_json(OPEN_METEO_ELEVATION_URL, params)
        values = data.get("elevation") if isinstance(data, dict) else None
        if not values or len(values) != len(batch):
            raise ApiError("The elevation service returned an unexpected answer.")
        result.extend(values)
    return result


def _elevations_open_topo_data(points: list) -> list:
    result = []
    for number, batch in enumerate(_batches(points, ELEVATION_BATCH)):
        if number:
            time.sleep(1.1)  # this service allows one request per second
        locations = "|".join(f"{lat:.5f},{lon:.5f}" for lat, lon in batch)
        data = _get_json(OPEN_TOPO_DATA_URL, {"locations": locations})
        results = data.get("results") if isinstance(data, dict) else None
        if not results or len(results) != len(batch):
            raise ApiError("The backup elevation service returned an unexpected answer.")
        for item in results:
            result.append(item.get("elevation"))
    return result


# --------------------------------------------------------------------------- wind

def get_wind_for_points(points: list) -> list:
    """Current wind for each (lat, lon) point as (speed m/s, direction degrees it blows FROM)."""
    result = []
    for batch in _batches(points, WIND_BATCH):
        params = {
            "latitude": ",".join(f"{lat:.4f}" for lat, _ in batch),
            "longitude": ",".join(f"{lon:.4f}" for _, lon in batch),
            "current": "wind_speed_10m,wind_direction_10m",
            "wind_speed_unit": "ms",
        }
        data = _get_json(OPEN_METEO_FORECAST_URL, params)
        if isinstance(data, dict):  # one location comes back as an object, several as a list
            data = [data]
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


def get_wind_data(lat: float, lon: float) -> tuple:
    """Current wind at one point: (speed m/s, direction it blows FROM)."""
    return get_wind_for_points([(lat, lon)])[0]
