# Local data security

CycloRoute stores route history, local road reports, a small route-response cache, and logs on the current device. It does not send saved history or local reports to the routing, geocoding, elevation, or weather providers. Place names and coordinates entered for a route are sent to the public services needed to calculate that route.

The application uses per-user directories, restricts managed POSIX directories to mode `0700` and regular files to `0600`, and refuses managed file paths that are symlinks or owned by another user. History, reports, and the route-response cache are stored in SQLite databases. If a legacy checkout `data/cycloroute.db` exists and is eligible for copying, it is copied without overwriting an existing destination.

Public service availability and privacy policies are controlled by their respective providers. The project README links to each provider; review their privacy policies before using this application with sensitive locations.