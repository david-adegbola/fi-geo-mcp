# Changelog

All notable changes to `fi-geo-mcp` are documented in this file.

## [1.1.0] - 2026-12-08
### Added
- **17 new tools (23 in total):** `lookup_property_fi` and `get_terrain_fi` (NLS, caller's key), `get_forest_inventory_fi` (Luke MS-NFI 2023), `query_harvest_notices_fi`, `query_key_habitats_fi`, `query_heritage_sites_fi`, `query_soil_fi`, `query_groundwater_flood_fi`, `get_site_constraints_fi`, `get_ground_conditions_fi`, `search_datasets_fi`, `get_vegetation_index_fi` (Copernicus, caller's client), `run_geo_operation_fi`, `render_map_fi`, `export_fi`, `get_crs_reference_fi` and `get_data_sources_fi`.
- **Remote HTTP auth:** Auth0 bearer-token validation for the hosted `streamable-http` deployment; NLS and Copernicus credentials stay per-request headers.
- **Distribution:** PyPI publishing via trusted publishing (`uvx fi-geo-mcp`) alongside the GHCR runtime image.

### Changed
- Server `instructions`, the `site_spatial_brief_fi` prompt, README, PRD and site now describe all nine data providers and which tools need a key.
- Install instructions use the published PyPI package and `ghcr.io/david-adegbola/fi-geo-mcp` image; the hosted endpoint is marked as not live yet.

## [1.0.0] - 2026-12-07
### Added
- **Offline CRS Utilities:** `transform_coordinates` (`EPSG:4326` <-> `EPSG:3067`, single points & `densify_pts=21` bounding boxes, Finland envelope checks, swapped-axis hints).
- **NLS Geocoding & Geographic Names:** `geocode_place_fi`, `reverse_geocode_fi`, and `query_geographic_names_fi` with HTTP Basic Auth, secret redaction, `limit` caps, and `CC BY 4.0` attribution.
- **Forestry (`Metsäkeskus`):** `query_forest_stands_fi` querying Finnish Forest Centre open forest stand WFS 2.0.0 GeoJSON API by bounding box (`CC BY 4.0`).
- **Environment (`SYKE`):** `query_protected_areas_fi` querying Finnish Environment Institute INSPIRE Protected Sites / Natura 2000 WFS 2.0.0 GeoJSON API by bounding box (`CC BY 4.0`).
- **MCP Resources & Prompts:** `fi-geo://crs/reference`, `fi-geo://sources`, and `site_spatial_brief_fi` prompt, plus `ToolAnnotations`, typed `outputSchema` / `structuredContent`, and server `instructions`.
- **Dual Transports & Auth Isolation:** `stdio` (default, zero `stdout` pollution) and stateless `streamable-http` (`/mcp`, `/health`, per-request `X-NLS-API-Key` header passthrough) with CLI flags (`--transport`, `--host`, `--port`, `--allow-env-key-fallback`).
- **DevOps, Docs Site & CI:** 100% Docker-only workflow, static SEO documentation landing page (`site/`), GitHub Actions CI, GitHub Pages deploy, and GHCR multi-arch Docker publishing.
