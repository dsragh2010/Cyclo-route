import json
import os
from typing import Any

from physics import (haversine_distance, bearing, gravitational_resistance,
                     rolling_resistance, aerodynamic_drag)
from api_handler import (ApiError, elevation_key, geocode_location, get_route,
                         get_elevations, get_wind_data_multi)
from database import (DATA_DIR, create_tables, insert_route, insert_segment_logs,
                      get_local_reports)

DEFAULT_SURFACE = "asphalt"
MIN_SEGMENT_LENGTH = 0.5  # metres
CHUNK_LENGTH = 500  # metres
REPORT_RADIUS = 300  # metres
WIND_SPACING = 5000  # metres; weather models are coarse, so one wind lookup per 5 km is enough
CACHE_PATH = str(DATA_DIR / "route_cache.json")


def build_segment(point_a, point_b, elevations) -> dict[str, Any] | None:
    if point_a == point_b:
        return None

    lon1, lat1 = point_a
    lon2, lat2 = point_b

    length = haversine_distance(lat1, lon1, lat2, lon2)
    if length < MIN_SEGMENT_LENGTH:
        return None

    heading = bearing(lat1, lon1, lat2, lon2)
    rise = elevations[elevation_key(lat2, lon2)] - elevations[elevation_key(lat1, lon1)]
    gradient = rise / length * 100

    return {
        "lat": lat1,
        "lon": lon1,
        "length": length,
        "bearing": heading,
        "gradient": gradient,
        "surface": DEFAULT_SURFACE,
    }


def road_distance(points):
    """Length in metres along a list of [lon, lat] points (sum of the small steps)."""
    total = 0
    for i in range(1, len(points)):
        lon1, lat1 = points[i - 1]
        lon2, lat2 = points[i]
        total += haversine_distance(lat1, lon1, lat2, lon2)
    return total


def chunk_boundaries(coords, chunk_length=CHUNK_LENGTH):
    """Indices of the route points where chunks start and end.

    A chunk's gradient only needs the height at its two ends, so these are the ONLY
    points that need an elevation lookup. That keeps API usage small."""
    boundaries = [0]
    distance = 0
    for i in range(1, len(coords)):
        lon1, lat1 = coords[i - 1]
        lon2, lat2 = coords[i]
        distance += haversine_distance(lat1, lon1, lat2, lon2)
        if distance >= chunk_length:
            boundaries.append(i)
            distance = 0
    if boundaries[-1] < len(coords) - 1:  # leftover piece at the end of the route
        boundaries.append(len(coords) - 1)
    return boundaries


def build_chunks(coords, elevations, chunk_length=CHUNK_LENGTH) -> list[dict[str, Any]]:
    """Cut the route into chunks of about chunk_length metres of road."""
    boundaries = chunk_boundaries(coords, chunk_length)
    chunks = []
    for first, last in zip(boundaries, boundaries[1:]):
        chunk = build_segment(coords[first], coords[last], elevations)
        if chunk is None:
            continue
        distance = road_distance(coords[first:last + 1])
        # build_segment used the straight line; rescale so the gradient matches road length
        chunk["gradient"] = chunk["gradient"] * chunk["length"] / distance
        chunk["length"] = distance
        chunks.append(chunk)
    return chunks


def wind_blocks(route_chunks, spacing=WIND_SPACING):
    """Group consecutive chunks into blocks about `spacing` metres long.

    Returns (sample_points, block_of_chunk): one (lat, lon) to look up wind for per
    block, and for every chunk the index of the block it belongs to."""
    sample_points = []
    block_of_chunk = []
    travelled = 0
    current_block = -1
    for chunk in route_chunks:
        block = int(travelled // spacing)
        if block != current_block:
            sample_points.append((chunk["lat"], chunk["lon"]))
            current_block = block
        block_of_chunk.append(len(sample_points) - 1)
        travelled += chunk["length"]
    return sample_points, block_of_chunk


def analyse_chunk(chunk, mass, v_bike, wind_speed, wind_direction):
    f_grav = gravitational_resistance(mass, chunk["gradient"])
    f_roll = rolling_resistance(mass, chunk["gradient"], chunk["surface"])
    f_aero = aerodynamic_drag(v_bike, chunk["bearing"], wind_speed, wind_direction)

    total_force = f_grav + f_roll + f_aero
    pedal_force = max(total_force, 0)
    time_taken = chunk["length"] / v_bike
    energy = pedal_force * chunk["length"]

    return {
        "length": chunk["length"],
        "gradient": chunk["gradient"],
        "surface": chunk["surface"],
        "f_grav": f_grav,
        "f_roll": f_roll,
        "f_aero": f_aero,
        "total_force": total_force,
        "time": time_taken,
        "energy": energy,
    }


def save_cache(key, route_coords, route_elev):
    DATA_DIR.mkdir(exist_ok=True)
    elev_list = []
    for (lat, lon), height in route_elev.items():
        elev_list.append([lat, lon, height])
    with open(CACHE_PATH, "w") as f:
        json.dump({"key": key, "coords": route_coords, "elevations": elev_list}, f)


def load_cache(key):
    if not os.path.exists(CACHE_PATH):
        return None, None
    with open(CACHE_PATH) as f:
        data = json.load(f)
    if data.get("key") != key:
        return None, None
    route_elev = {}
    for lat, lon, height in data["elevations"]:
        route_elev[(lat, lon)] = height
    return data["coords"], route_elev


def apply_local_reports(route_chunks, surface):
    reports = get_local_reports(active_only=True)
    affected = 0
    for item in route_chunks:
        item["surface"] = surface
        for report in reports:
            gap = haversine_distance(item["lat"], item["lon"], report["lat"], report["lon"])
            if gap <= REPORT_RADIUS:
                if report["surface"] != item["surface"]:
                    affected += 1
                item["surface"] = report["surface"]
                break
    return affected


def get_route_data(start, end, key):
    """Route points and elevations, from the cache or the web.
    Returns (coords, elevations, None) or (None, None, error message)."""
    route_coords, route_elev = load_cache(key)

    if route_coords is None:
        route_coords = get_route(start["lat"], start["lon"], end["lat"], end["lon"])
        if not route_coords:
            return None, None, "Route lookup failed"
        route_coords = route_coords[::3]  # every 3rd point is plenty for 500 m chunks
        needed = [route_coords[i] for i in chunk_boundaries(route_coords)]
        try:
            route_elev = get_elevations(needed)
        except ApiError as error:
            return None, None, str(error)
        save_cache(key, route_coords, route_elev)

    # a cache from an older version or a partly failed lookup must not crash the analysis
    for i in chunk_boundaries(route_coords):
        lon, lat = route_coords[i]
        if elevation_key(lat, lon) not in route_elev:
            return None, None, "Elevation data is missing for part of the route"
    return route_coords, route_elev, None


def analyse_route(start, end, mass, v_bike, surface):
    """Full pipeline: route -> elevation -> chunks -> local reports -> wind ->
    physics per chunk -> log to SQLite. Returns (summary, None) or (None, error)."""
    if mass <= 0 or v_bike <= 0:
        return None, "Mass and speed must be greater than zero"
    if (round(start["lat"], 4), round(start["lon"], 4)) == \
            (round(end["lat"], 4), round(end["lon"], 4)):
        return None, "Start and destination are the same place"

    start_name = start["display_name"].split(",")[0]
    end_name = end["display_name"].split(",")[0]
    # coordinates are part of the key so two different places with the same name
    # never share a cached route
    key = (f"{start_name}|{end_name}|{start['lat']:.3f},{start['lon']:.3f}|"
           f"{end['lat']:.3f},{end['lon']:.3f}")
    route_coords, route_elev, error = get_route_data(start, end, key)
    if error:
        return None, error

    route_chunks = build_chunks(route_coords, route_elev)
    if not route_chunks:
        return None, "Route is too short to analyse"
    affected = apply_local_reports(route_chunks, surface)

    sample_points, block_of_chunk = wind_blocks(route_chunks)
    try:
        winds = get_wind_data_multi(sample_points)
    except ApiError as error:
        return None, str(error)
    if winds is None or len(winds) != len(sample_points):
        return None, "Wind lookup failed"

    route_id = insert_route(start_name + " to " + end_name, start_name, end_name)

    results = []
    rows = []
    for index in range(len(route_chunks)):
        speed, direction = winds[block_of_chunk[index]]
        r = analyse_chunk(route_chunks[index], mass, v_bike, speed, direction)
        results.append(r)
        power = r["energy"] / r["time"]
        rows.append((route_id, index, r["length"], r["gradient"], r["surface"],
                     speed, direction, mass, v_bike,
                     r["f_grav"], r["f_roll"], r["f_aero"], power, r["time"]))
    insert_segment_logs(rows)

    total_distance = 0
    total_energy = 0
    total_time = 0
    for r in results:
        total_distance += r["length"]
        total_energy += r["energy"]
        total_time += r["time"]

    summary = {"results": results, "distance": total_distance,
               "energy": total_energy, "time": total_time, "affected": affected}
    return summary, None


def main():
    create_tables()
    starts = geocode_location("Salem Junction")
    ends = geocode_location("Namakkal")
    if not starts or not ends:
        print("Place not found")
        return
    result, error = analyse_route(starts[0], ends[0], 85, 6, DEFAULT_SURFACE)
    if error:
        print(error)
    else:
        print(len(result["results"]), "chunks")
        print(round(result["energy"] / 1000), "kJ")
        print(round(result["time"] / 60), "minutes")
        print(result["affected"], "chunks changed by local reports")


if __name__ == "__main__":
    main()
