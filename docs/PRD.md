# Product Requirements Document (PRD) — `fi-geo-mcp`

## 1. Vision & One-Liner

**`fi-geo-mcp`** is an open-source Model Context Protocol (MCP) server in Python that gives AI agents structured, reliable, and license-compliant access to Finnish open spatial data—covering the National Land Survey of Finland (NLS), Finnish Forest Centre (Metsäkeskus), Natural Resources Institute Finland (Luke), Finnish Environment Institute (SYKE), Finnish Heritage Agency (Museovirasto), Geological Survey of Finland (GTK), Finnish Meteorological Institute (FMI), the avoindata.suomi.fi catalogue and Copernicus Sentinel-2, plus deterministic Finnish coordinate reference system (CRS) utilities.

---

## 2. Problem Statement

AI agents working on Finnish geography, real estate, forestry, logistics, or environmental tasks fail reliably when interacting with raw Finnish geospatial APIs:

1. **CRS Confusion:** Finnish public datasets use `EPSG:3067` (ETRS-TM35FIN, meters), while LLMs default to `EPSG:4326` (WGS84, degrees) and frequently swap `(lon, lat)` vs `(lat, lon)`.
2. **Context-Window Bloat:** Raw OGC API Features / GML / GeoJSON payloads contain deeply nested metadata and hundreds of features that overwhelm agent context windows.
3. **Auth & Error Fragility:** NLS Open Data APIs require personal API keys (`NLS_API_KEY`) and return inconsistent HTTP/upstream errors that agents struggle to handle without leaking secrets.
4. **Fragmented Attribution:** Open Finnish datasets require mandatory `CC BY 4.0` attribution that ad-hoc scripts omit.

---

## 3. Target Personas

- **GIS / Geospatial Developers & Data Scientists (Finland/Nordics):** Connecting Claude Desktop, Cursor, or custom AI agents to authoritative Finnish spatial APIs without writing boilerplate `pyproj` + `httpx` wrappers.
- **Forestry, PropTech & Environmental AI Builders:** Building spatial workflows combining site lookup, municipality resolution, place-name verification, Metsäkeskus forest stands, and SYKE Natura 2000 / protected areas.
- **Open-Source Contributors:** Developers who want a clean, 100% Dockerized, zero-host-dependency MCP server template for OGC APIs.

---

## 4. Scope (v1.1, 23 tools)

v1.0 shipped the first six tools. Phases 5 and 6 (see `docs/TASKS.md`) grew the scope to 23 tools; `docs/API_SPEC.md` is the per-tool contract.

### In Scope

1. **Locate:** `transform_coordinates` (offline), `geocode_place_fi`, `reverse_geocode_fi`, `query_geographic_names_fi`, `lookup_property_fi` (NLS cadastral parcels, no owner data), `search_datasets_fi` (avoindata.suomi.fi metadata).
2. **Forest:** `query_forest_stands_fi`, `query_harvest_notices_fi`, `query_key_habitats_fi` (Metsäkeskus), `get_forest_inventory_fi` (Luke MS-NFI 2023 satellite estimates).
3. **Context:** `query_protected_areas_fi`, `query_groundwater_flood_fi` (SYKE), `query_heritage_sites_fi` (Museovirasto), `query_soil_fi` (GTK), `get_ground_conditions_fi` (FMI), and the one-call screen `get_site_constraints_fi`.
4. **Analyse:** `run_geo_operation_fi` (offline geometry), `get_terrain_fi` (NLS 2 m elevation model), `get_vegetation_index_fi` (Sentinel-2 NDVI via Copernicus Data Space).
5. **Output:** `render_map_fi` (static SVG), `export_fi` (GeoJSON/CSV), and the resource fallbacks `get_crs_reference_fi` and `get_data_sources_fi`.
6. **Keys:** callers bring their own credentials. The five NLS tools need an NLS API key; `get_vegetation_index_fi` needs a Copernicus OAuth client; the other 17 tools need no key.
7. **Read-Only MCP Resources & Prompts:** `fi-geo://crs/reference`, `fi-geo://sources`, and the prompts `site_spatial_brief_fi`, `plot_screening_fi`, `forest_check_fi`, `flood_soil_check_fi` and `property_map_fi`.
8. **Dual Transport:** `stdio` (default for local MCP clients) and stateless `streamable-http` (`/mcp`, `/health`, per-request credential headers, Auth0 bearer authentication for the hosted deployment).
9. **Distribution:** PyPI package (`uvx fi-geo-mcp`) and a multi-arch runtime image on GHCR.
10. **100% Docker-Only Workflow:** Build, lint, test, and run strictly via `Makefile` + Docker Compose.
11. **Static Technical Documentation Landing Page (`site/`):** Lightweight, zero-dependency HTML/CSS landing page with SEO, Open Graph previews, and JSON-LD (see `docs/DOCS_SITE_AND_SEO.md`).

### Non-Goals (v1)

- No interactive web application, dashboard, or user-facing SaaS UI (only the static technical documentation landing page in `site/`).
- No database or persistent caching layer (stateless v1).
- No raster map tile rendering (WMTS/WMS), raw raster downloads, or `gdal`. Raster sources (elevation, forest inventory, NDVI) are returned as summaries only.
- No paid/agreement-only NLS APIs (`sopimus-paikkatieto.maanmittauslaitos.fi`).

---

## 5. Success Metrics (v1 KPIs)

- **CRS Accuracy:** Match `pyproj` reference transforms within `0.01 m` and keep forward/inverse/forward drift below `0.15 m` after documented output rounding across all 5 Finnish reference cities.
- **Zero Host Footprint:** `make build`, `make lint`, `make test`, and `make run` succeed on a host containing only Git and Docker Compose v2.
- **Zero Secret Leakage:** 100% of error-handling and logging tests confirm `NLS_API_KEY` never appears in tool errors, URLs, or `stderr` logs.
- **Context Safety:** All list-returning tools enforce hard `limit` caps and return concise normalized JSON.
