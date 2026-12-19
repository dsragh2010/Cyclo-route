from datetime import datetime, timezone


class Coordinate:
    def __init__(self, latitude, longitude, elevation_m=None):
        self.latitude = latitude
        self.longitude = longitude
        self.elevation_m = elevation_m

    def __eq__(self, other):
        if not isinstance(other, Coordinate):
            return False
        return (self.latitude == other.latitude
                and self.longitude == other.longitude
                and self.elevation_m == other.elevation_m)

    def __repr__(self):
        return (f"Coordinate(latitude={self.latitude!r}, longitude={self.longitude!r}, "
                f"elevation_m={self.elevation_m!r})")


class Chunk:
    def __init__(self, index, start, end, distance_m, elevation_gain_m=0.0,
                 gradient_rad=0.0, surface="asphalt", speed_mps=5.0):
        self.index = index
        self.start = start
        self.end = end
        self.distance_m = distance_m
        self.elevation_gain_m = elevation_gain_m
        self.gradient_rad = gradient_rad
        self.surface = surface
        self.speed_mps = speed_mps

    @property
    def midpoint(self):
        return Coordinate(
            (self.start.latitude + self.end.latitude) / 2,
            (self.start.longitude + self.end.longitude) / 2,
        )


class Wind:
    def __init__(self, speed_mps, direction_deg):
        self.speed_mps = speed_mps
        self.direction_deg = direction_deg


class ChunkResult:
    def __init__(self, chunk, gravity_force_n, rolling_force_n,
                 aerodynamic_force_n, pedal_force_n, time_s, energy_j, power_w):
        self.chunk = chunk
        self.gravity_force_n = gravity_force_n
        self.rolling_force_n = rolling_force_n
        self.aerodynamic_force_n = aerodynamic_force_n
        self.pedal_force_n = pedal_force_n
        self.time_s = time_s
        self.energy_j = energy_j
        self.power_w = power_w


class RouteResult:
    def __init__(self, route_id, name, coordinates, chunks=None, total_distance_m=0.0,
                 total_climb_m=0.0, total_time_s=0.0, total_energy_j=0.0,
                 ranking_score=0.0, explanation="", warnings=None):
        self.route_id = route_id
        self.name = name
        self.coordinates = coordinates
        self.chunks = [] if chunks is None else chunks
        self.total_distance_m = total_distance_m
        self.total_climb_m = total_climb_m
        self.total_time_s = total_time_s
        self.total_energy_j = total_energy_j
        self.ranking_score = ranking_score
        self.explanation = explanation
        self.warnings = [] if warnings is None else warnings


class Report:
    def __init__(self, report_id, latitude, longitude, radius_m, report_type,
                 notes="", created_at=None):
        self.report_id = report_id
        self.latitude = latitude
        self.longitude = longitude
        self.radius_m = radius_m
        self.report_type = report_type
        self.notes = notes
        if created_at is None:
            created_at = datetime.now(timezone.utc).isoformat()
        self.created_at = created_at

    def __eq__(self, other):
        if not isinstance(other, Report):
            return False
        return (self.report_id == other.report_id
                and self.latitude == other.latitude
                and self.longitude == other.longitude
                and self.radius_m == other.radius_m
                and self.report_type == other.report_type
                and self.notes == other.notes
                and self.created_at == other.created_at)

    def __repr__(self):
        return (f"Report(report_id={self.report_id!r}, latitude={self.latitude!r}, "
                f"longitude={self.longitude!r}, radius_m={self.radius_m!r}, "
                f"report_type={self.report_type!r}, notes={self.notes!r}, "
                f"created_at={self.created_at!r})")