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

- [ ] **5.1** Upgrade the MCP SDK to `mcp>=2.x` for MCP `2026-07-28` (stateless core: no `initialize` handshake or `Mcp-Session-Id`). Update the stack lock in `AGENTS.md` and `pyproject.toml`, migrate `FastMCP`/auth imports in `server.py` and `auth.py`, keep `stdio` working, re-verify protected-resource metadata, `WWW-Authenticate`, and RFC 8707 resource validation in `tests/test_auth.py` and `tests/test_transports.py`, and confirm older-protocol clients still connect. Verify `make check` green.
- [ ] **5.2** Add resource fallback tools for clients without MCP resource support: read-only, offline tools returning the same JSON as `fi-geo://crs/reference` and `fi-geo://sources` (reuse `render_crs_reference_json` / `render_sources_json`). Specify them in `docs/API_SPEC.md` first, add tests confirming parity with the resources and CC BY 4.0 attribution, and update the expected tool count in `tests/test_auth.py`. Verify `make check` green.
