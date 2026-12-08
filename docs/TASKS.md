# Phased Execution Roadmap — `fi-geo-mcp`

Check off each task `[x]` in the same atomic Conventional Commit once `make check` passes inside Docker.

---

## Phase 0: Specifications, Docker Foundation & CI

- [x] **0.0** Create Docker-only foundation (`Dockerfile`, `docker-compose.yml`, `.devcontainer/devcontainer.json`, `Makefile`, `pyproject.toml`, `.env.example`, `.gitignore`, `.dockerignore`).
- [x] **0.1** Create Progressive-Disclosure specification suite (`AGENTS.md`, `CLAUDE.md`, and `docs/*.md`).
- [x] **0.2** Create Docker-based GitHub Actions CI pipeline (`.github/workflows/ci.yml`).
- [x] **0.3** Initialize Git repo (`git init -b main`), commit baseline specs & scaffolding, and verify `make build` succeeds inside Docker.

---

## Phase 1: Core Package, Config, Errors, Schemas & CRS Engine (Offline)

*Prerequisite: Phase 0 approved. Branch: `feat/phase-1-core-crs`*

- [x] **1.1** Scaffold `src/fi_geo_mcp/__init__.py`, `config.py` (`pydantic-settings`, `SecretStr` for `NLS_API_KEY`, `stderr` logging setup), and `errors.py` (`ToolErrorResponse`, domain exceptions, secret redaction filter).
- [x] **1.2** Implement `src/fi_geo_mcp/schemas/common.py`, `schemas/crs.py`, `schemas/geocoding.py`, and `schemas/geographic_names.py` matching `docs/API_SPEC.md` 1:1.
- [x] **1.3** Implement `src/fi_geo_mcp/crs.py` (cached `pyproj.Transformer(..., always_xy=True)`, Finland bounds checks, axis-swap hint, single-point & `densify_pts=21` bbox transforms).
- [x] **1.4** Implement `src/fi_geo_mcp/tools/crs.py` (`transform_coordinates`) and full unit test suite in `tests/test_crs.py` (Helsinki, Joensuu, Turku, Vaasa, Rovaniemi + edge cases). Verify `make check` green.

---

## Phase 2: NLS Async Client & Spatial Tools (Mocked via `respx`)

*Prerequisite: Phase 1 green. Branch: `feat/phase-2-nls-tools`*

- [x] **2.1** Implement `src/fi_geo_mcp/clients/base.py` (`BaseSpatialClient`, `httpx.AsyncClient` timeouts, `follow_redirects=False`, HTTP status-to-error mapping) and `clients/nls.py` (HTTP Basic Auth, Geocoding v2 `/search` & `/reverse`, Geographic Names `/collections/places/items`).
- [x] **2.2** Add `tests/conftest.py` and `tests/test_nls_client.py` (auth header check, 401/403/429/5xx/timeout/parse errors, secret redaction test).
- [x] **2.3** Implement `src/fi_geo_mcp/tools/geocoding.py` (`geocode_place_fi`, `reverse_geocode_fi`) and `tests/test_tools_geocoding.py` (happy path, EPSG:3067 reverse conversion, empty results, out-of-bounds, upstream errors).
- [x] **2.4** Implement `src/fi_geo_mcp/tools/geographic_names.py` (`query_geographic_names_fi` with result capping, `truncated` flag, optional compact GeoJSON) and `tests/test_tools_geographic_names.py`. Verify `make check` green.

---

## Phase 3: MCP Resources, FastMCP Server Wiring & Transports

*Prerequisite: Phase 2 green. Branch: `feat/phase-3-mcp-server`*

- [x] **3.1** Implement `src/fi_geo_mcp/resources.py` (`fi-geo://crs/reference`, `fi-geo://sources`) and `tests/test_resources.py` (confirming offline operation without `NLS_API_KEY` and `CC BY 4.0` metadata).
- [x] **3.2** Implement `src/fi_geo_mcp/server.py` (`FastMCP("fi-geo-mcp")`, shared `httpx.AsyncClient` lifespan, tool/resource registration, `stdio` & `streamable-http` entrypoint, strict `stderr`-only logging).
- [x] **3.3** Smoke-test both `make run` (`stdio`) and `make run-http` (`streamable-http` on port `8000`) inside Docker, and verify `make check` green.

---

## Phase 4: Integration Verification, Docs Landing Page & Release Polish

*Prerequisite: Phase 3 green. Branch: `chore/phase-4-release-polish`*

- [x] **4.1** Implement `tests/test_integration_nls.py` (`@pytest.mark.integration`) and verify live NLS calls via `make test-integration` (when `NLS_API_KEY` is provided).
- [x] **4.2** Build the static technical documentation landing page in `site/` (`index.html`, `styles.css` with `:root` tokens, `robots.txt`, `sitemap.xml`, `site.webmanifest`, PNG `og-image.png` / favicons, and `WebSite` + `SoftwareApplication` JSON-LD) per `docs/DOCS_SITE_AND_SEO.md`.
- [x] **4.3** Add `README.md` with quickstart, Claude Desktop / Cursor Docker `stdio` config snippet, `streamable-http` usage, and `CC BY 4.0` attribution notice.
- [x] **4.4** Final audit: verify `docker build --target runtime .` builds cleanly, `make check` passes, `site/` SEO/OG/JSON-LD assets validate with zero placeholder domains, and CI workflow is green.

---

## Phase 5: Protocol Currency & Client Compatibility

- [x] **5.1** Upgrade the MCP SDK to `mcp>=2.x` for MCP `2026-07-28` (stateless core: no `initialize` handshake or `Mcp-Session-Id`). Update the stack lock in `AGENTS.md` and `pyproject.toml`, migrate `FastMCP`/auth imports in `server.py` and `auth.py`, keep `stdio` working, re-verify protected-resource metadata, `WWW-Authenticate`, and RFC 8707 resource validation in `tests/test_auth.py` and `tests/test_transports.py`, and confirm older-protocol clients still connect. Verify `make check` green.
- [x] **5.2** Add resource fallback tools for clients without MCP resource support: read-only, offline tools returning the same JSON as `fi-geo://crs/reference` and `fi-geo://sources` (reuse `render_crs_reference_json` / `render_sources_json`). Specify them in `docs/API_SPEC.md` first, add tests confirming parity with the resources and CC BY 4.0 attribution, and update the expected tool count in `tests/test_auth.py`. Verify `make check` green.

---

## Phase 6: Site-Assessment Tool Expansion

Applies to every task below: specify the tool's rules, `limit` caps and upstream behaviour in `docs/API_SPEC.md` §2 and its input/output models in `src/fi_geo_mcp/schemas/`, validate inputs with a Pydantic input model applied via `_input_schema_from` (parity is enforced by `tests/test_tool_schemas.py`), keep tools read-only with `CC BY 4.0` (or the source's licence) attribution, add the upstream API to `AGENTS.md` §2 and its licence to `docs/COMPLIANCE_LEGAL.md`, mock upstream calls with `respx`, and verify `make check` green. Endpoints marked *(unverified)* must be confirmed against the live GetCapabilities/collections response before implementation. Tool names follow the existing `*_fi` convention.

- [x] **6.1** `query_harvest_notices_fi`: Metsäkeskus forest-use declarations WFS (`/rajapinnat/v1/forestusedeclaration/ows`) within a Finland bbox; return cutting method, declaration/arrival date, area, and dual-CRS centroid.
- [x] **6.2** `query_key_habitats_fi`: Metsäkeskus habitat WFS (`/rajapinnat/v1/habitat/ows`) for Forest Act key habitats (erityisen tärkeät elinympäristöt) within a bbox.
- [x] **6.3** `query_heritage_sites_fi`: Finnish Heritage Agency WFS (`geoserver.museovirasto.fi/geoserver/rajapinta_suojellut/wfs`) for ancient monuments, RKY areas, protected buildings, and World Heritage sites within a bbox.
- [x] **6.4** `get_ground_conditions_fi`: FMI open data WFS stored queries for nearest-station soil frost (`fmi::observations::soil::hourly::simple`), snow depth and daily weather, plus the HARMONIE point forecast. Report station distance and observation time; no FMI key required.
- [x] **6.5** `search_datasets_fi`: avoindata.suomi.fi CKAN `package_search` with capped rows; return title, publisher, licence, formats, and API/landing URLs. Never fetch dataset contents.
- [x] **6.6** `get_site_constraints_fi`: one call combining protected areas (SYKE), key habitats (6.2), heritage sites (6.3), and water bodies with optional buffer distance. Query layers concurrently; a failed or slow layer yields a per-layer warning and partial result, not a failed call. Per-layer attribution and caps.
- [x] **6.7** `run_geo_operation_fi`: offline, fixed operation set only (buffer, intersect, area, length, distance) over caller-supplied GeoJSON in EPSG:4326/3067, with vertex/feature count caps. Never evaluate code or expressions. Requires adding a geometry library (e.g. `shapely`) to the `AGENTS.md` stack lock.
- [x] **6.8** `lookup_property_fi`: NLS cadastral OGC API Features (`kiinteisto-avoin/simple-features/v3`, collection `PalstanSijaintitiedot`) by property ID (kiinteistötunnus, filter `kiinteistotunnus=`) or point; uses the caller's `X-NLS-API-Key`. Verified live 2026-12-08.
- [x] **6.9** `get_terrain_fi`: NLS elevation model WCS 2.0.1 (`ortokuvat-ja-korkeusmallit/wcs/v2`, coverage `korkeusmalli_2m`, `format=text/plain` ASCII grid) summary for a point or bbox (≤ 10 km a side, ≤ 200 cells a side via power-of-two `scaleFactor`): elevation, slope, aspect statistics; no raw raster in output. Uses the caller's NLS key. Verified live 2026-12-08.
- [x] **6.10** `get_forest_inventory_fi`: Luke MVMI rasters (mean height `keskipituus`, age, volume by species, land class; CC BY 4.0) for a point with a 1-9 pixel window. Reads the 16-bit MS-NFI 2023 GeoTIFFs with HTTP Range requests and a built-in LZW tile decoder (no new dependency); see `docs/ARCHITECTURE.md` §8. Covers the proposed `get_canopy_height`.
- [x] **6.11** `query_soil_fi`: GTK soil map WFS (`gtkdata.gtk.fi/.../GTK_Maapera_WFS`) for soil type (peat vs mineral) within a bbox; GTK open licence = CC BY 4.0 (confirmed).
- [x] **6.12** `query_groundwater_flood_fi`: SYKE groundwater areas and flood hazard zones WFS within a bbox; add both layers to 6.6 once available.
- [x] **6.13** `get_vegetation_index_fi`: Copernicus Data Space Sentinel Hub Statistical API for NDVI statistics over a capped polygon/time range. Caller-supplied Copernicus credentials via request header only (same pattern as `X-NLS-API-Key`); never a shared server credential. Document quota and cloud-cover handling.
- [x] **6.14** `render_map_fi` / `export_fi`: render a static map image and export results as GeoJSON/GeoPackage. Interactive output via MCP Apps depends on task 5.1 (SDK 2.x). Done as SVG map and GeoJSON/CSV export; GeoPackage and PNG not implemented (see `docs/API_SPEC.md` §2, Analysis).
