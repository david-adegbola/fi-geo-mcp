# Changelog

All notable changes to `fi-geo-mcp` are documented in this file.

## [0.2.0] - 2026-12-07
### Added
- **v2 Forestry (`Metsäkeskus`):** Added `query_forest_stands_fi` tool querying Finnish Forest Centre open forest stand WFS/GeoJSON API by bounding box (`EPSG:4326` or `EPSG:3067`) with `CC BY 4.0` attribution.
- **v2 Environment (`SYKE`):** Added `query_protected_areas_fi` tool querying Finnish Environment Institute (SYKE) open Natura 2000 / nature conservation areas WFS/GeoJSON API by bounding box with `CC BY 4.0` attribution.
- **GitHub Automation:** Added `.github/workflows/pages.yml` (GitHub Pages docs deployment) and `.github/workflows/release-docker.yml` (GHCR multi-arch `runtime` Docker image publishing on `v*` tags).
- **License & Changelog:** Added MIT `LICENSE` and `CHANGELOG.md`.

## [0.1.0] - 2026-12-07
### Added
- Offline `transform_coordinates` tool (`EPSG:4326` <-> `EPSG:3067`, single points & `densify_pts=21` bounding boxes, Finland bounds & swapped-axis hints).
- NLS Geocoding API v2 tools (`geocode_place_fi`, `reverse_geocode_fi`) with HTTP Basic Auth and secret redaction.
- NLS Geographic Names OGC API – Features v1 tool (`query_geographic_names_fi`) with hard `limit` caps and optional compact GeoJSON.
- Read-only MCP resources (`fi-geo://crs/reference`, `fi-geo://sources`).
- Dual MCP transports (`stdio` and `streamable-http`), 100% Docker-only workflow, static SEO documentation landing page (`site/`), and full offline + live integration test suites.
