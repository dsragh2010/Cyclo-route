"""Route analysis: split a route into ~500 m chunks and run the physics on each chunk."""

import json
import logging
from typing import Any

import api_handler
import config
import database
import physics
from api_handler import ApiError
from models import AnalysisResult, Chunk, Place, Point, ProgressCallback

log = logging.getLogger(__name__)

CACHE_PATH = database.DATA_DIR / "route_cache.json"


# --------------------------------------------------------------------------- geometry


def to_points(coords: list[list[float]]) -> list[Point]:
    """Routing servers give [lon, lat]; the rest of the code uses (lat, lon)."""
    return [(lat, lon) for lon, lat in coords]


def thin_points(points: list[Point], step: int = config.THIN_STEP) -> list[Point]:
    """Keep every step-th point, and always the last one so the route still ends at the destination."""
    thinned = points[::step]
    if points and thinned[-1] != points[-1]:
        thinned.append(points[-1])
    return thinned


def build_segment(p1: Point, p2: Point) -> dict[str, Any]:
    """One tiny straight piece of road between two consecutive route points."""
    return {"start": p1, "end": p2, "length": physics.haversine_distance(*p1, *p2)}


def build_chunks(segments: list[dict[str, Any]], target_m: float = config.CHUNK_LENGTH_M) -> list[Chunk]:
    """Merge consecutive tiny segments into chunks of about target_m metres."""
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

    if current is not None:  # leftover at the end of the route
        if chunks and current["length"] < target_m / 2:
            chunks[-1]["end"] = current["end"]  # too short to stand alone: glue onto the last chunk
            chunks[-1]["length"] += current["length"]
        else:
            chunks.append(current)

    for chunk in chunks:
        chunk["bearing"] = physics.bearing(*chunk["start"], *chunk["end"])
        chunk["lat"] = (chunk["start"][0] + chunk["end"][0]) / 2  # midpoint, used for wind and reports
        chunk["lon"] = (chunk["start"][1] + chunk["end"][1]) / 2
    return chunks


def chunks_from_points(points: list[Point]) -> list[Chunk]:
    """Build route chunks from a list of (lat, lon) points."""
    segments = [build_segment(points[i - 1], points[i]) for i in range(1, len(points))]
    return build_chunks(segments)


def boundary_points(chunks: list[Chunk]) -> list[Point]:
    """Return the points where chunks begin or end so elevation is only fetched there."""
    return [chunks[0]["start"]] + [chunk["end"] for chunk in chunks]


def clamp(value: float, low: float, high: float) -> float:
    """Restrict value to the range [low, high]."""
    return max(low, min(high, value))


def fill_missing(values: list[float | None]) -> tuple[list[float], int]:
    """Replace None elevations with the previous known value (the first known one at the start).

    Returns (filled_values, count_filled) so the caller can warn the user.
    """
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


def add_gradients(chunks: list[Chunk], elevations: list[float]) -> None:
    """Gradient % = rise / run * 100, from the elevation at each end of the chunk."""
    for i, chunk in enumerate(chunks):
        chunk["elev_start"] = elevations[i]
        chunk["elev_end"] = elevations[i + 1]
        raw = (chunk["elev_end"] - chunk["elev_start"]) / chunk["length"] * 100 if chunk["length"] > 0 else 0.0
        chunk["gradient"] = clamp(raw, -config.MAX_GRADIENT, config.MAX_GRADIENT)


def assign_wind_samples(chunks: list[Chunk]) -> list[Point]:
    """Give every chunk the index of the wind sample covering it; return the sample points.

    One sample per config.WIND_SAMPLE_M of route keeps us to a single weather request.
    """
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


# --------------------------------------------------------------------------- local knowledge


def apply_local_knowledge(
    chunk: Chunk, reports: list[dict[str, Any]], base_surface: str
) -> tuple[str, float, list[str]]:
    """Return (surface, speed_factor, notes) for a chunk after considering rider reports.

    A report covers a chunk when the chunk midpoint is within the report radius plus half the
    chunk length (so a circle that only touches the end of a chunk still counts).
    """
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
        effect_surface: str = effect["surface"]
        effect_speed: float = effect["speed_factor"]
        if physics.surface_crr(effect_surface) > physics.surface_crr(surface):
            surface = effect_surface  # never make a bad road look better
        speed_factor = min(speed_factor, effect_speed)
        if effect["label"] not in notes:
            notes.append(effect["label"])
    return surface, speed_factor, notes


# --------------------------------------------------------------------------- physics per chunk


def analyse_chunk(
    chunk: Chunk, mass: float, v_bike: float, wind_speed: float, wind_direction: float, surface: str
) -> dict[str, float]:
    """Calculate forces, time, energy and power for one chunk. v_bike is in m/s."""
    gravity = physics.gravitational_resistance(mass, chunk["gradient"])
    rolling = physics.rolling_resistance(mass, chunk["gradient"], surface)
    aero = physics.aerodynamic_drag(v_bike, chunk["bearing"], wind_speed, wind_direction)

    pedal_force = max(gravity + rolling + aero, 0.0)  # negative total = coasting, no pedalling needed
    time_s = chunk["length"] / v_bike
    energy_j = pedal_force * chunk["length"]  # work = force x distance
    return {
        "force_gravity": gravity,
        "force_rolling": rolling,
        "force_aero": aero,
        "time_s": time_s,
        "energy_j": energy_j,
        "power": energy_j / time_s,  # J/s = W
    }


# --------------------------------------------------------------------------- cache


def _cache_key(start: Place, end: Place) -> str:
    """Build a cache key from start/end coordinates and chunking settings."""
    return (
        f"{start['lat']:.4f},{start['lon']:.4f}>{end['lat']:.4f},{end['lon']:.4f}"
        f"|{config.CHUNK_LENGTH_M}|{config.THIN_STEP}"
    )  # settings are part of the key: changing them invalidates old entries


def _load_cache() -> dict[str, object]:
    """Load the route cache from disk, returning an empty dict on failure."""
    try:
        with CACHE_PATH.open(encoding="utf-8") as file:
            data = json.load(file)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):  # missing or corrupted file: just start fresh
        return {}


def _save_cache(cache: dict[str, object]) -> None:
    """Persist the route cache to disk, dropping old entries if needed."""
    while len(cache) > config.CACHE_LIMIT:
        cache.pop(next(iter(cache)))  # dicts remember insertion order, so this drops the oldest
    try:
        CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        with CACHE_PATH.open("w", encoding="utf-8") as file:
            json.dump(cache, file)
    except OSError as exc:
        log.warning("Could not write route cache: %s", exc)


# --------------------------------------------------------------------------- the whole pipeline


def resolve_place(place: str | Place, bias: tuple[float, float] | None = None) -> Place:
    """Accept a place dict or typed text and return a Place TypedDict."""
    if isinstance(place, dict):
        return place
    text = str(place or "").strip()
    if not text:
        raise ValueError("Please enter a start and a destination.")
    return api_handler.search_places(text, limit=1, bias=bias)[0]


def short_name(place: Place) -> str:
    """Return the first part of a place name for display."""
    return place["display_name"].split(",")[0].strip()


def _elevation_filled_warning(count: int) -> str:
    """Build the warning message for missing elevation points."""
    return f"{count} elevation point(s) were missing and estimated from neighbours."


def _ignore_progress(message: str) -> None:
    """Discard progress messages when no callback is provided."""
    del message


def _chunks_from_cache(entry: object) -> tuple[list[Point], list[float], int] | None:  # noqa: C901, PLR0911
    """Validate a cache entry and return (points, elevations, filled) or None."""
    if not isinstance(entry, dict):
        return None
    raw_points = entry.get("points")
    if not isinstance(raw_points, list):
        return None
    points = []
    for p in raw_points:
        if not isinstance(p, (list, tuple)) or len(p) != 2:  # noqa: PLR2004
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


def _load_route_data(
    start: Place, end: Place, report: ProgressCallback, *, use_cache: bool
) -> tuple[list[Chunk], list[str]]:
    """Return chunks and warnings, using the network only when needed."""
    key = _cache_key(start, end)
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


def analyse_route(
    start: str | Place,
    end: str | Place,
    mass: float,
    v_bike: float,
    surface: str = "asphalt",
    *,
    progress: ProgressCallback | None = None,
    use_cache: bool = True,
    bias: tuple[float, float] | None = None,
) -> AnalysisResult:
    """Analyse a whole trip.

    start / end: a place dict {'display_name', 'lat', 'lon'} or typed text.
    mass in kg, v_bike in m/s. progress is an optional function that receives status text.
    Returns a dict with chunks, totals, warnings and the elevation profile.
    """
    report = progress or _ignore_progress
    if mass <= 0 or v_bike <= 0:
        raise ValueError("Mass and speed must be greater than zero.")

    report("Looking up places...")
    start = resolve_place(start, bias)
    end = resolve_place(end, bias)

    chunks, warnings = _load_route_data(start, end, report, use_cache=use_cache)
    sample_points = assign_wind_samples(chunks)

    report("Fetching wind...")
    try:
        winds = api_handler.get_wind_for_points(sample_points)
    except ApiError as exc:
        warnings.append(f"Wind data unavailable ({exc}) - assumed calm.")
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

    report("Saving results...")
    route_id = None
    run_at = None
    log_rows: list[dict[str, Any]] = []
    try:
        route_id = database.get_or_create_route(
            f"{short_name(start)} to {short_name(end)}", start["display_name"], end["display_name"]
        )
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
        run_at = database.insert_segment_logs(log_rows)  # type: ignore[arg-type]
    except database.DatabaseError as exc:
        warnings.append(f"Results could not be saved to the database ({exc}).")

    result: AnalysisResult = {
        "start": start,
        "end": end,
        "route_id": route_id,
        "run_at": run_at,
        "chunks": chunks,
        "totals": totals,  # type: ignore[typeddict-item]
        "profile": profile,
        "warnings": warnings,
    }
    return result
