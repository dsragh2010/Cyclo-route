"""Named constants for the entire project.

Centralising magic numbers makes them easy to change and explain to a reviewer.
Physics constants stay in physics.py because they are part of the formulas.
"""
from typing import TypedDict


class KnowledgeKind(TypedDict):
    label: str
    surface: str
    speed_factor: float


# --------------------------------------------------------------------------- paths

DATA_DIR_NAME = "data"       # database and route cache
LOGS_DIR_NAME = "logs"       # log files (gitignored)

# --------------------------------------------------------------------------- API endpoints

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
PHOTON_URL = "https://photon.komoot.io/api/"
ROUTING_SERVERS = [
    "https://routing.openstreetmap.de/routed-bike/route/v1/driving",
    "https://router.project-osrm.org/route/v1/bicycle",
]
OPEN_METEO_ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"
OPEN_TOPO_DATA_URL = "https://api.opentopodata.org/v1/srtm90m"
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# --------------------------------------------------------------------------- API behaviour

USER_AGENT = "CycloRoute/1.0 (student project)"
TIMEOUT_S = 20               # seconds before a single request is considered dead
RETRY_DELAY_S = 2            # waits 2 s, then 4 s, between retries on 429/5xx
ELEVATION_BATCH = 100        # both elevation services accept at most 100 points per request
WIND_BATCH = 50              # wind forecast batch size
ELEVATION_OM_SLEEP_S = 0.3   # polite pause between Open-Meteo elevation batches
ELEVATION_OTD_SLEEP_S = 1.1  # OpenTopoData allows one request per second
GEOCODE_LIMIT = 5            # max place candidates returned by the search

# --------------------------------------------------------------------------- route analysis

CHUNK_LENGTH_M = 500         # target road distance per chunk
THIN_STEP = 3                # keep every 3rd route point; elevation data is only ~90 m resolution
WIND_SAMPLE_M = 5000         # one wind lookup per 5 km of route
MAX_GRADIENT = 20.0          # elevation noise can fake cliffs; clamp to +/- 20 %
MIN_ROUTE_M = 50             # shorter than this means start and end are the same place
CACHE_LIMIT = 20             # remember at most this many routes in route_cache.json

# --------------------------------------------------------------------------- local knowledge

# What a local-knowledge report does to the chunks it covers.
# surface: the road behaves like this surface (only used if it is worse than the real one)
# speed_factor: the rider slows to this fraction of their normal speed
KNOWLEDGE_KINDS: dict[str, KnowledgeKind] = {
    "waterlogged":  {"label": "Waterlogged or flooded", "surface": "waterlogged", "speed_factor": 0.6},
    "potholes":     {"label": "Potholes or broken road", "surface": "potholed", "speed_factor": 0.75},
    "loose_gravel": {"label": "Loose gravel or sand", "surface": "gravel", "speed_factor": 0.8},
    "roadworks":    {"label": "Roadworks", "surface": "gravel", "speed_factor": 0.5},
}

# --------------------------------------------------------------------------- GUI defaults

DEFAULT_MASS_KG = 85         # rider + bicycle, default spinbox value
DEFAULT_SPEED_KMH = 20       # default spinbox value
MASS_MIN_KG = 30
MASS_MAX_KG = 250
SPEED_MIN_KMH = 5
SPEED_MAX_KMH = 60
DEFAULT_KNOWLEDGE_RADIUS_M = 250  # radius for local knowledge reports
