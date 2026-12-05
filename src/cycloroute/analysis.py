import json
import logging
import os
from typing import cast

from . import api_handler, app_paths, config, database, physics, private_files
from .api_handler import ApiError

log = logging.getLogger(__name__)

CACHE_PATH = app_paths.user_cache_dir() / "route_cache.json"


def to_points(coords):
    return [(lat, lon) for lon, lat in coords]


def thin_points(points, step=config.THIN_STEP):
    thinned = points[::step]
    if points and thinned[-1] != points[-1]:
        thinned.append(points[-1])
    return thinned


def build_segment(p1, p2):
    return {"start": p1, "end": p2, "length": physics.haversine_distance(*p1, *p2)}


def build_chunks(segments, target_m=config.CHUNK_LENGTH_M):
    chunks = []
    current = None
    for segment in segments:
        if current is None:
            current = {"start": segment["start"], "end": segment["end"], "length": 0.0}
        current["end"] = segment["end"]
        current["length"] += segment["length"]
        if current["length"] >= target_m:
            chunks.append(current)
            current = None

    if current is not None:
        if chunks and current["length"] < target_m / 2:
            chunks[-1]["end"] = current["end"]
            chunks[-1]["length"] += current["length"]
        else:
            chunks.append(current)

    for chunk in chunks:
        chunk["bearing"] = physics.bearing(*chunk["start"], *chunk["end"])
        chunk["lat"] = (chunk["start"][0] + chunk["end"][0]) / 2
        chunk["lon"] = (chunk["start"][1] + chunk["end"][1]) / 2
    return chunks


def chunks_from_points(points):
    segments = [build_segment(points[i - 1], points[i]) for i in range(1, len(points))]
    return build_chunks(segments)


def boundary_points(chunks):
    return [chunks[0]["start"]] + [chunk["end"] for chunk in chunks]


def clamp(value, low, high):
    return max(low, min(high, value))


def fill_missing(values):
    """Fill missing elevation samples and return how many were filled."""
    known = [v for v in values if v is not None]
    if not known:
        raise ApiError("No elevation data was returned for this route.")
    filled = []
    last = known[0]
    count_filled = 0
    for value in values:
        if value is not None:
            last = value
        else:
            count_filled += 1
        filled.append(last)
    return filled, count_filled


def add_gradients(chunks, elevations):
    for i, chunk in enumerate(chunks):
        chunk["elev_start"] = elevations[i]
        chunk["elev_end"] = elevations[i + 1]
        raw = (chunk["elev_end"] - chunk["elev_start"]) / chunk["length"] * 100 if chunk["length"] > 0 else 0.0
        chunk["gradient"] = clamp(raw, -config.MAX_GRADIENT, config.MAX_GRADIENT)


def assign_wind_samples(chunks):
    sample_points = []
    cumulative = 0.0
    last_block = -1
    for chunk in chunks:
        block = int(cumulative // config.WIND_SAMPLE_M)
        if block != last_block:
            sample_points.append((chunk["lat"], chunk["lon"]))
            last_block = block
        chunk["wind_index"] = len(sample_points) - 1
        chunk["distance_start"] = cumulative
        cumulative += chunk["length"]
    return sample_points


def apply_local_knowledge(chunk, reports, base_surface):
    surface = base_surface
    speed_factor = 1.0
    notes = []
    for report in reports:
        effect = config.KNOWLEDGE_KINDS.get(report["kind"])
        if effect is None:
            continue
        distance = physics.haversine_distance(chunk["lat"], chunk["lon"], report["lat"], report["lon"])
        if distance > report["radius_m"] + chunk["length"] / 2:
            continue
        effect_surface = effect["surface"]
        effect_speed = effect["speed_factor"]
        if physics.surface_crr(effect_surface) > physics.surface_crr(surface):
            surface = effect_surface
        speed_factor = min(speed_factor, cast(float, effect_speed))
        if effect["label"] not in notes:
            notes.append(effect["label"])
    return surface, speed_factor, notes


def analyse_chunk(chunk, mass, v_bike, wind_speed, wind_direction, surface):
    gravity = physics.gravitational_resistance(mass, chunk["gradient"])
    rolling = physics.rolling_resistance(mass, chunk["gradient"], surface)
    aero = physics.aerodynamic_drag(v_bike, chunk["bearing"], wind_speed, wind_direction)

    pedal_force = max(gravity + rolling + aero, 0.0)
    time_s = chunk["length"] / v_bike
    energy_j = pedal_force * chunk["length"]
    return {
        "force_gravity": gravity,
        "force_rolling": rolling,
        "force_aero": aero,
        "time_s": time_s,
        "energy_j": energy_j,
        "power": energy_j / time_s,
    }


def _cache_key(start, end):
    return (
        f"{start['lat']:.4f},{start['lon']:.4f}>{end['lat']:.4f},{end['lon']:.4f}"
        f"|{config.CHUNK_LENGTH_M}|{config.THIN_STEP}"
    )


def _load_cache():
    if not private_files.ensure_private_file(CACHE_PATH, create=False):
        return {}
    try:
        with CACHE_PATH.open(encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_cache(cache):
    while len(cache) > config.CACHE_LIMIT:
        cache.pop(next(iter(cache)))
    if not private_files.ensure_private_file(CACHE_PATH, create=False):
        return
    temporary_path = None
    try:
        descriptor, temporary_path = private_files.create_private_temp_file(
            CACHE_PATH.parent, prefix=f".{CACHE_PATH.name}."
        )
        with os.fdopen(descriptor, "w", encoding="utf-8") as file:
            json.dump(cache, file)
        os.replace(temporary_path, CACHE_PATH)
    except OSError as exc:
        log.warning("Could not write route cache: %s", exc)
    finally:
        if temporary_path is not None:
            try:
                temporary_path.unlink(missing_ok=True)
            except OSError as exc:
                log.warning("Could not remove temporary route cache %s: %s", temporary_path, exc)


def resolve_place(place, bias=None):
    if isinstance(place, dict):
        return place
    text = str(place or "").strip()
    if not text:
        raise ValueError("Please enter a start and a destination.")
    return api_handler.search_places(text, limit=1, bias=bias)[0]


def short_name(place):
    return place["display_name"].split(",")[0].strip()


def _elevation_filled_warning(count):
    return f"{count} elevation point(s) were missing and estimated from neighbours."


def _ignore_progress(message):
    del message


def _chunks_from_cache(entry):
    if not isinstance(entry, dict):
        return None
    raw_points = entry.get("points")
    if not isinstance(raw_points, list):
        return None
    points = []
    for p in raw_points:
        if not isinstance(p, (list, tuple)) or len(p) != 2:
            return None
        lat, lon = p
        if not isinstance(lat, (int, float)) or not isinstance(lon, (int, float)):
            return None
        points.append((float(lat), float(lon)))
    if not points:
        return None
    elevations = entry.get("elevations")
    if not isinstance(elevations, list):
        return None
    for e in elevations:
        if not isinstance(e, (int, float)):
            return None
    elevations = [float(e) for e in elevations]
    filled = entry.get("filled")
    if not isinstance(filled, int):
        return None
    chunks = chunks_from_points(points)
    if not chunks or len(elevations) != len(chunks) + 1:
        return None
    return points, elevations, filled


def _alternative_cache_suffix(index):
    """Use the normal cache key for the first route and suffixes for the others."""
    return "" if index == 1 else f"#alt{index}"


def _load_route_data(start, end, report, *, use_cache, route_coords=None, cache_suffix=""):
    key = _cache_key(start, end) + cache_suffix
    cache = _load_cache()
    cached = cache.get(key) if use_cache else None
    if cached:
        result = _chunks_from_cache(cached)
        if result is not None:
            points, elevations, filled = result
            chunks = chunks_from_points(points)
            report("Using saved route data...")
            add_gradients(chunks, elevations)
            warnings = []
            if filled:
                warnings.append(_elevation_filled_warning(filled))
            return chunks, warnings

    report("Finding a cycling route...")
    coords = route_coords
    if coords is None:
        coords = api_handler.get_route(start["lat"], start["lon"], end["lat"], end["lon"])
    points = thin_points(to_points(coords))
    chunks = chunks_from_points(points)
    if not chunks or sum(c["length"] for c in chunks) < config.MIN_ROUTE_M:
        raise ValueError("Start and destination are too close together to analyse.")

    report(f"Reading elevation at {len(chunks) + 1} points...")
    raw_elevations = api_handler.get_elevations(boundary_points(chunks))
    elevations, filled_count = fill_missing(raw_elevations)
    cache[key] = {"points": points, "elevations": elevations, "filled": filled_count}
    _save_cache(cache)
    add_gradients(chunks, elevations)
    warnings = []
    if filled_count:
        warnings.append(_elevation_filled_warning(filled_count))
    return chunks, warnings


def _apply_wind_and_physics(chunks, mass, v_bike, surface, warnings, report):
    sample_points = assign_wind_samples(chunks)

    report("Fetching wind...")
    try:
        winds = api_handler.get_wind_for_points(sample_points)
    except ApiError as exc:
        warnings.append(f"Wind data unavailable, assumed calm. {exc}")
        winds = [(0.0, 0.0)] * len(sample_points)

    report("Applying local knowledge...")
    try:
        reports = database.get_active_local_knowledge()
    except database.DatabaseError as exc:
        warnings.append(f"Local knowledge could not be read ({exc}).")
        reports = []

    report("Running the physics...")
    for chunk in chunks:
        wind_speed, wind_direction = winds[chunk["wind_index"]]
        chunk_surface, speed_factor, notes = apply_local_knowledge(chunk, reports, surface)
        chunk_speed = v_bike * speed_factor
        chunk.update(analyse_chunk(chunk, mass, chunk_speed, wind_speed, wind_direction, chunk_surface))
        chunk.update(
            {
                "wind_speed": wind_speed,
                "wind_direction": wind_direction,
                "surface": chunk_surface,
                "v_bike": chunk_speed,
                "notes": notes,
            }
        )


def _route_totals_and_profile(chunks):
    distance_m = sum(c["length"] for c in chunks)
    energy_j = sum(c["energy_j"] for c in chunks)
    time_s = sum(c["time_s"] for c in chunks)
    totals = {
        "distance_m": distance_m,
        "energy_j": energy_j,
        "time_s": time_s,
        "avg_power_w": energy_j / time_s,
        "climb_m": sum(max(c["elev_end"] - c["elev_start"], 0.0) for c in chunks),
    }
    profile = [(c["distance_start"], c["elev_start"]) for c in chunks]
    profile.append((distance_m, chunks[-1]["elev_end"]))
    return totals, profile


def _save_route_logs(start, end, mass, chunks, warnings, report, route_name):
    report("Saving results...")
    route_id = None
    run_at = None
    log_rows = []
    try:
        route_id = database.get_or_create_route(route_name, start["display_name"], end["display_name"])
        for index, chunk in enumerate(chunks):
            log_rows.append(
                {
                    "route_id": route_id,
                    "chunk_index": index,
                    "length": chunk["length"],
                    "gradient": chunk["gradient"],
                    "surface": chunk["surface"],
                    "wind_speed": chunk["wind_speed"],
                    "wind_direction": chunk["wind_direction"],
                    "rider_mass": mass,
                    "v_bike": chunk["v_bike"],
                    "force_gravity": chunk["force_gravity"],
                    "force_rolling": chunk["force_rolling"],
                    "force_aero": chunk["force_aero"],
                    "power": chunk["power"],
                    "time_s": chunk["time_s"],
                }
            )
        run_at = database.insert_segment_logs(log_rows)
    except database.DatabaseError as exc:
        warnings.append(f"Results could not be saved to the database ({exc}).")
    return route_id, run_at


def _finish_analysis(start, end, mass, v_bike, surface, chunks, warnings, report, route_name):
    """Run wind, local knowledge, physics, and logging for prepared route chunks."""
    _apply_wind_and_physics(chunks, mass, v_bike, surface, warnings, report)
    totals, profile = _route_totals_and_profile(chunks)
    route_id, run_at = _save_route_logs(start, end, mass, chunks, warnings, report, route_name)

    result = {
        "start": start,
        "end": end,
        "route_id": route_id,
        "run_at": run_at,
        "chunks": chunks,
        "totals": totals,
        "profile": profile,
        "warnings": warnings,
    }
    return result


def analyse_route(start, end, mass, v_bike, surface="asphalt", *, progress=None, use_cache=True, bias=None):
    """Analyse a route; places may be names or lookup results, mass is kg, speed is m/s."""
    report = progress or _ignore_progress
    if mass <= 0 or v_bike <= 0:
        raise ValueError("Mass and speed must be greater than zero.")

    report("Looking up places...")
    start = resolve_place(start, bias)
    end = resolve_place(end, bias)
    chunks, warnings = _load_route_data(start, end, report, use_cache=use_cache)
    return _finish_analysis(
        start,
        end,
        mass,
        v_bike,
        surface,
        chunks,
        warnings,
        report,
        f"{short_name(start)} to {short_name(end)}",
    )


def _cached_alternative_count(start, end, cache):
    """Count the saved alternatives if every cache entry is valid."""
    count = 0
    base_key = _cache_key(start, end)
    marker = cache.get(base_key + "#alternatives")
    if not isinstance(marker, dict):
        return 0
    cached_count = marker.get("count")
    if not isinstance(cached_count, int) or not 1 <= cached_count <= api_handler.MAX_ROUTES:
        return 0
    for index in range(1, cached_count + 1):
        key = base_key + _alternative_cache_suffix(index)
        if _chunks_from_cache(cache.get(key)) is None:
            return 0
        count += 1
    return count


def analyse_alternatives(
    start_name, end_name, mass, v_bike, surface="asphalt", *, progress=None, use_cache=True, bias=None
):
    """Analyse each route option that the routing service provides."""
    report = progress or _ignore_progress
    if mass <= 0 or v_bike <= 0:
        raise ValueError("Mass and speed must be greater than zero.")

    report("Looking up places...")
    start = resolve_place(start_name, bias)
    end = resolve_place(end_name, bias)
    cache = _load_cache() if use_cache else {}
    cached_count = _cached_alternative_count(start, end, cache) if use_cache else 0
    route_coords = None
    if cached_count:
        route_count = cached_count
    else:
        report("Finding route alternatives...")
        route_coords = api_handler.get_routes(start["lat"], start["lon"], end["lat"], end["lon"])
        route_count = len(route_coords)

    base_name = f"{short_name(start)} to {short_name(end)}"
    results = []
    for index in range(1, route_count + 1):
        suffix = _alternative_cache_suffix(index)
        coords = route_coords[index - 1] if route_coords is not None else None
        chunks, warnings = _load_route_data(
            start,
            end,
            report,
            use_cache=use_cache,
            route_coords=coords,
            cache_suffix=suffix,
        )
        route_name = base_name if index == 1 else f"{base_name} (alt {index})"
        result = _finish_analysis(start, end, mass, v_bike, surface, chunks, warnings, report, route_name)
        result.update(
            {
                "route_name": route_name,
                "distance_m": result["totals"]["distance_m"],
                "time_s": result["totals"]["time_s"],
                "energy_j": result["totals"]["energy_j"],
                "total_climb_m": result["totals"]["climb_m"],
            }
        )
        results.append(result)
    if use_cache and route_coords is not None:
        cache = _load_cache()
        cache[_cache_key(start, end) + "#alternatives"] = {"count": route_count}
        _save_cache(cache)
    return results
