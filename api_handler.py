import time

import requests

WIND_VARIABLES = "wind_speed_10m,wind_direction_10m"
OPEN_METEO_FORECAST = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_ELEVATION = "https://api.open-meteo.com/v1/elevation"
OPEN_TOPO_DATA = "https://api.opentopodata.org/v1/srtm90m"
BATCH_SIZE = 100  # both elevation services accept at most 100 points per request


class ApiError(Exception):
    """A web service failed or refused the request. The message is written for the
    user, so the GUI can show it as it is."""


def explain_failure(service, response):
    """Readable message for a bad HTTP response. Open-Meteo explains which limit was
    hit in a JSON "reason" field, so we include it instead of just the status code."""
    reason = ""
    try:
        body = response.json()
        if isinstance(body, dict):
            reason = str(body.get("reason") or body.get("error") or "")
    except ValueError:
        pass  # the body was not JSON
    if not reason and response.status_code == 429:
        reason = "rate limit reached, try again later"
    return f"{service} returned {response.status_code}: {reason}".rstrip(": ")


def request_json(service, url, params, timeout=30):
    """GET a URL and return its JSON. Any failure becomes an ApiError."""
    headers = {"User-Agent": "CycloRoute/1.0 (student project)"}
    try:
        response = requests.get(url, params=params, headers=headers, timeout=timeout)
    except requests.exceptions.RequestException as error:
        raise ApiError(f"{service} request failed: {error}") from error
    if response.status_code != 200:
        raise ApiError(explain_failure(service, response))
    try:
        return response.json()
    except ValueError as error:
        raise ApiError(f"{service} sent an unreadable answer") from error


def get_wind_data(lat, lon):
    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": WIND_VARIABLES,
        "wind_speed_unit": "ms",
    }
    try:
        response = requests.get(url, params=params, timeout=10)
        if response.status_code != 200:
            print("API returned an error:", response.status_code)
            return None, None
        data = response.json()
        return data["current"]["wind_speed_10m"], data["current"]["wind_direction_10m"]
    except requests.exceptions.RequestException as e:
        print("Weather request failed:", e)
        return None, None


def get_wind_data_multi(points):
    """Current wind for many (lat, lon) points in one request. Returns a list of
    (speed m/s, direction deg) in the same order, or raises ApiError.
    Open-Meteo counts every point as one API call, so keep the list short."""
    lats = []
    lons = []
    for lat, lon in points:
        lats.append(str(lat))
        lons.append(str(lon))

    params = {
        "latitude": ",".join(lats),
        "longitude": ",".join(lons),
        "current": WIND_VARIABLES,
        "wind_speed_unit": "ms",
    }
    data = request_json("Open-Meteo wind", OPEN_METEO_FORECAST, params)
    if isinstance(data, dict):  # a single point comes back as one object, not a list
        data = [data]
    try:
        return [(place["current"]["wind_speed_10m"], place["current"]["wind_direction_10m"])
                for place in data]
    except (KeyError, TypeError) as error:
        raise ApiError("Open-Meteo wind sent an unexpected answer") from error


def geocode_location(place_name, limit=5):
    url = "https://nominatim.openstreetmap.org/search"
    params = {"q": place_name, "format": "json", "limit": limit}
    headers = {"User-Agent": "CycloRoute/1.0 (student project)"}
    try:
        response = requests.get(url, params=params, headers=headers, timeout=10)
        if response.status_code != 200:
            print("API returned an error:", response.status_code)
            return []
        data = response.json()
        if not data:
            print("No matches found")
            return []

        matches = []
        for place in data:
            matches.append({
                "display_name": place["display_name"],
                "lat": float(place["lat"]),
                "lon": float(place["lon"]),
            })
        return matches
    except requests.exceptions.RequestException as e:
        print("Geocoding request failed:", e)
        return []


def geocode_fuzzy(query, limit=5):
    url = "https://photon.komoot.io/api/"
    params = {"q": query, "limit": limit}
    headers = {"User-Agent": "CycloRoute/1.0 (student project)"}
    try:
        response = requests.get(url, params=params, headers=headers, timeout=10)
        if response.status_code != 200:
            print("Photon API returned an error:", response.status_code)
            return []

        candidates = []
        for feature in response.json().get("features", []):
            lon, lat = feature["geometry"]["coordinates"]
            props = feature["properties"]
            parts = [props.get("name"), props.get("state"), props.get("country")]
            label = ", ".join(part for part in parts if part)
            if label:
                candidates.append({"display_name": label, "lat": lat, "lon": lon})
        return candidates
    except (requests.exceptions.RequestException, KeyError, ValueError) as e:
        print("Fuzzy geocoding failed:", e)
        return []


def get_route(start_lat, start_lon, end_lat, end_lon) -> list | None:
    url = (f"https://router.project-osrm.org/route/v1/bicycle/"
           f"{start_lon},{start_lat};{end_lon},{end_lat}")
    params = {"overview": "full", "geometries": "geojson"}
    headers = {"User-Agent": "CycloRoute/1.0 (student project)"}
    try:
        response = requests.get(url, params=params, headers=headers, timeout=30)
        if response.status_code != 200:
            print("API returned an error:", response.status_code)
            return None
        data = response.json()
        if not data["routes"]:
            print("No route found")
            return None
        return data["routes"][0]["geometry"]["coordinates"]
    except requests.exceptions.RequestException as e:
        print("Routing request failed:", e)
        return None


def elevation_key(lat, lon):
    return (round(lat, 6), round(lon, 6))


def elevations_from_open_meteo(points):
    """Heights (m) for a list of (lat, lon). Raises ApiError on any failure."""
    heights = []
    for start in range(0, len(points), BATCH_SIZE):
        batch = points[start:start + BATCH_SIZE]
        params = {"latitude": ",".join(str(lat) for lat, lon in batch),
                  "longitude": ",".join(str(lon) for lat, lon in batch)}
        data = request_json("Open-Meteo elevation", OPEN_METEO_ELEVATION, params)
        got = data.get("elevation") if isinstance(data, dict) else None
        if not got or len(got) != len(batch):
            raise ApiError("Open-Meteo elevation sent an unexpected answer")
        heights.extend(got)
        if start + BATCH_SIZE < len(points):
            time.sleep(1)
    return heights


def elevations_from_opentopodata(points):
    """Same job with OpenTopoData (SRTM 90 m). Its limit counts requests, not points:
    1 request/second and 1000/day, 100 points each, so a route is usually one request."""
    heights = []
    for start in range(0, len(points), BATCH_SIZE):
        batch = points[start:start + BATCH_SIZE]
        params = {"locations": "|".join(f"{lat},{lon}" for lat, lon in batch)}
        data = request_json("OpenTopoData", OPEN_TOPO_DATA, params)
        results = data.get("results") if isinstance(data, dict) else None
        if not results or len(results) != len(batch):
            raise ApiError("OpenTopoData sent an unexpected answer")
        heights.extend(result["elevation"] for result in results)
        if start + BATCH_SIZE < len(points):
            time.sleep(1.1)
    return heights


ELEVATION_PROVIDERS = [
    ("Open-Meteo", elevations_from_open_meteo),
    ("OpenTopoData", elevations_from_opentopodata),
]


def get_elevations(route_coords):
    """Elevation for [lon, lat] points as {(lat, lon): metres}. Raises ApiError.

    The whole list goes to ONE provider. If it fails (for example HTTP 429) the next
    provider gets the whole list again. We never mix providers inside one route,
    because two data sets differ by a few metres, which would corrupt the gradient
    of any chunk whose two ends came from different sources."""
    points = [(lat, lon) for lon, lat in route_coords]
    problems = []
    for name, fetch in ELEVATION_PROVIDERS:
        try:
            heights = fetch(points)
            if any(height is None for height in heights):
                raise ApiError(f"{name} has no elevation data for part of this route")
        except ApiError as error:
            problems.append(str(error))
            continue
        return {elevation_key(lat, lon): height
                for (lat, lon), height in zip(points, heights)}
    raise ApiError("Elevation lookup failed. " + " | ".join(problems))
