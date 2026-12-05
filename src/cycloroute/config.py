NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
PHOTON_URL = "https://photon.komoot.io/api/"

ROUTING_SERVERS = [
    "https://routing.openstreetmap.de/routed-bike/route/v1/bicycle",
    "https://router.project-osrm.org/route/v1/bicycle",
]

OPEN_METEO_ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"
OPEN_TOPO_DATA_URL = "https://api.opentopodata.org/v1/srtm90m"
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

SERVICE_NOMINATIM = "Place search (Nominatim)"
SERVICE_PHOTON = "Place search (Photon)"
SERVICE_ROUTING = "Routing service"
SERVICE_ELEVATION = "Elevation service (Open-Meteo)"
SERVICE_ELEVATION_BACKUP = "Backup elevation service (OpenTopoData)"
SERVICE_WEATHER = "Weather service (Open-Meteo)"


USER_AGENT = "CycloRoute/0.1.0 (student project)"
TIMEOUT_S = 20
RETRY_DELAY_S = 2
ELEVATION_BATCH = 100
WIND_BATCH = 50
ELEVATION_OM_SLEEP_S = 0.3
ELEVATION_OTD_SLEEP_S = 1.1
GEOCODE_LIMIT = 5


CHUNK_LENGTH_M = 500
THIN_STEP = 3
WIND_SAMPLE_M = 5000
MAX_GRADIENT = 20.0
MIN_ROUTE_M = 50
CACHE_LIMIT = 20


KNOWLEDGE_KINDS = {
    "waterlogged": {"label": "Waterlogged or flooded", "surface": "waterlogged", "speed_factor": 0.6},
    "potholes": {"label": "Potholes or broken road", "surface": "potholed", "speed_factor": 0.75},
    "loose_gravel": {"label": "Loose gravel or sand", "surface": "gravel", "speed_factor": 0.8},
    "roadworks": {"label": "Roadworks", "surface": "gravel", "speed_factor": 0.5},
}


DEFAULT_MASS_KG = 85
DEFAULT_SPEED_KMH = 20
MASS_MIN_KG = 30
MASS_MAX_KG = 250
SPEED_MIN_KMH = 5
SPEED_MAX_KMH = 60
DEFAULT_KNOWLEDGE_RADIUS_M = 250
