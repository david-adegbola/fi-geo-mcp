# Product Requirements Document (PRD) — `fi-geo-mcp`

## 1. Vision & One-Liner
**`fi-geo-mcp`** is an open-source Model Context Protocol (MCP) server in Python that gives AI agents structured, reliable, and license-compliant access to Finnish open spatial data—covering the National Land Survey of Finland (Maanmittauslaitos / NLS), Finnish Forest Centre (Metsäkeskus), Finnish Environment Institute (SYKE), and deterministic Finnish coordinate reference system (CRS) utilities.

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

## 4. MVP Scope (v1)

### In Scope
1. **Offline CRS Utilities (`transform_coordinates`):** Single-point and bounding-box transformations between `EPSG:4326` and `EPSG:3067` with Finland bounds checks and axis-swap warnings. Works without `NLS_API_KEY`.
2. **NLS Forward Geocoding (`geocode_place_fi`):** Place name, street address, and cadastral ID search via NLS Geocoding API v2, returning normalized dual coordinates (`WGS84` + `ETRS-TM35FIN`), municipality, source, confidence, and attribution.
3. **NLS Reverse Geocoding (`reverse_geocode_fi`):** Nearest address/place lookup accepting either `EPSG:4326` or `EPSG:3067` coordinates within Finland.
4. **NLS Geographic Names (`query_geographic_names_fi`):** Query NLS Geographic Names OGC API – Features v1 (`places` collection) by spelling, bounding box, or `placeType`, capped to prevent context bloat, with optional compact GeoJSON.
5. **Metsäkeskus Forest Stands (`query_forest_stands_fi`):** Query Finnish Forest Centre open forest stand WFS 2.0.0 GeoJSON data by bounding box (no API key required).
6. **SYKE Protected Areas (`query_protected_areas_fi`):** Query Finnish Environment Institute INSPIRE Protected Sites / Natura 2000 WFS 2.0.0 GeoJSON data by bounding box (no API key required).
7. **Read-Only MCP Resources & Prompts:** `fi-geo://crs/reference`, `fi-geo://sources`, and `site_spatial_brief_fi`.
8. **Dual Transport:** `stdio` (default for local MCP clients) and stateless `streamable-http` (`/mcp`, `/health`, per-request `X-NLS-API-Key` passthrough).
9. **100% Docker-Only Workflow:** Build, lint, test, and run strictly via `Makefile` + Docker Compose.
10. **Static Technical Documentation Landing Page (`site/`):** Lightweight, zero-dependency HTML/CSS landing page documenting v1 tools, Finnish CRS conventions, Docker quickstart, and `CC BY 4.0` attribution, with production-grade SEO, Open Graph previews, and JSON-LD (see `docs/DOCS_SITE_AND_SEO.md`).

### Non-Goals (v1)
- No interactive web application, dashboard, or user-facing SaaS UI (only the static technical documentation landing page in `site/`).
- No database or persistent caching layer (stateless v1).
- No raster map tile rendering (WMTS/WMS) or heavy vector geometry clipping (`shapely`/`gdal`).
- No paid/agreement-only NLS APIs (`sopimus-paikkatieto.maanmittauslaitos.fi`).

---

## 5. Success Metrics (v1 KPIs)
- **CRS Accuracy:** Match `pyproj` reference transforms within `0.01 m` and keep forward/inverse/forward drift below `0.15 m` after documented output rounding across all 5 Finnish reference cities.
- **Zero Host Footprint:** `make build`, `make lint`, `make test`, and `make run` succeed on a host containing only Git and Docker Compose v2.
- **Zero Secret Leakage:** 100% of error-handling and logging tests confirm `NLS_API_KEY` never appears in tool errors, URLs, or `stderr` logs.
- **Context Safety:** All list-returning tools enforce hard `limit` caps (max 25) and return concise normalized JSON.
