# Changelog

All notable changes to `fi-geo-mcp` are documented in this file.

## [1.0.0] - 2026-12-07
### Added
- **Offline CRS Utilities:** `transform_coordinates` (`EPSG:4326` <-> `EPSG:3067`, single points & `densify_pts=21` bounding boxes, Finland envelope checks, swapped-axis hints).
- **NLS Geocoding & Geographic Names:** `geocode_place_fi`, `reverse_geocode_fi`, and `query_geographic_names_fi` with HTTP Basic Auth, secret redaction, `limit` caps, and `CC BY 4.0` attribution.
- **Forestry (`Metsäkeskus`):** `query_forest_stands_fi` querying Finnish Forest Centre open forest stand WFS 2.0.0 GeoJSON API by bounding box (`CC BY 4.0`).
- **Environment (`SYKE`):** `query_protected_areas_fi` querying Finnish Environment Institute INSPIRE Protected Sites / Natura 2000 WFS 2.0.0 GeoJSON API by bounding box (`CC BY 4.0`).
- **MCP Resources & Prompts:** `fi-geo://crs/reference`, `fi-geo://sources`, and `site_spatial_brief_fi` prompt, plus `ToolAnnotations`, typed `outputSchema` / `structuredContent`, and server `instructions`.
- **Dual Transports & Auth Isolation:** `stdio` (default, zero `stdout` pollution) and stateless `streamable-http` (`/mcp`, `/health`, per-request `X-NLS-API-Key` header passthrough) with CLI flags (`--transport`, `--host`, `--port`, `--allow-env-key-fallback`).
- **DevOps, Docs Site & CI:** 100% Docker-only workflow, static SEO documentation landing page (`site/`), GitHub Actions CI, GitHub Pages deploy, and GHCR multi-arch Docker publishing.
