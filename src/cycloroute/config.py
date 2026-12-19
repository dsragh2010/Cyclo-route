"""Application defaults and external service endpoints."""

from __future__ import annotations

GRAVITY = 9.81
AIR_DENSITY = 1.225
DRAG_COEFFICIENT = 0.9
FRONTAL_AREA_M2 = 0.4
CHUNK_LENGTH_M = 500.0
MAX_ROUTES = 3
REQUEST_TIMEOUT = (5.0, 20.0)
USER_AGENT = "CycloRoute/0.2 (local cycling route analyser)"

ROLLING_RESISTANCE = {
    "asphalt": 0.005,
    "concrete": 0.006,
    "paved": 0.008,
    "gravel": 0.015,
    "loose_gravel": 0.025,
    "mud": 0.035,
    "sand": 0.045,
}

REPORT_TYPES = {
    "waterlogging": {"surface": "mud", "speed_factor": 0.55},
    "potholes": {"surface": "paved", "speed_factor": 0.75},
    "loose gravel": {"surface": "loose_gravel", "speed_factor": 0.65},
    "roadworks": {"surface": "paved", "speed_factor": 0.6},
}

PHOTON_URL = "https://photon.komoot.io/api/"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OSM_ROUTING_URL = "https://routing.openstreetmap.de/routed-bike/route/v1/driving"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving"
OPEN_METEO_ELEVATION_URL = "https://api.open-meteo.com/v1/elevation"
OPEN_TOPO_DATA_URL = "https://api.opentopodata.org/v1/srtm90m"
OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
