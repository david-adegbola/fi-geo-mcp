# Architecture — `fi-geo-mcp`

## 1. System Overview

`fi-geo-mcp` is a containerized Python Model Context Protocol (MCP) server that gives AI agents structured, reliable access to Finnish open spatial data and Finnish coordinate reference system (CRS) transformations.

**v1 Scope (Unified 1.0.0):**

- Offline, deterministic CRS transformations between `EPSG:3067` (ETRS-TM35FIN) and `EPSG:4326` (WGS84) using `pyproj`.
- Live open-data spatial queries against Finnish public spatial APIs:
  - **NLS Geocoding API v2** (Pelias-compatible `/search` and `/reverse`).
  - **NLS Geographic Names OGC API – Features v1** (`/collections/places/items`).
  - **Metsäkeskus Open Forest Stands WFS v1** (`/rajapinnat/v1/stand/ows`, no API key).
  - **SYKE INSPIRE Protected Sites / Natura 2000 WFS** (`/geoserver/inspire_ps/wfs`, no API key).
- Read-only MCP Resources (`fi-geo://crs/reference`, `fi-geo://sources`) and prompt (`site_spatial_brief_fi`) with mandatory `CC BY 4.0` attribution.

---

## 2. High-Level Architecture

```text
+-------------------------------------------------------------+
|  MCP Client (Claude Desktop / Cursor / Windsurf / Agent)    |
+---------------------------+---------------------------------+
                            |  MCP over stdio (default)
                            |  OR streamable-http (Docker port)
                            v
+-------------------------------------------------------------+
|                 fi-geo-mcp (Docker Container)               |
|                                                             |
|  server.py (MCPServer entrypoint, tool & resource registry) |
|     |                                                       |
|     +---> tools/         (MCP tool handlers, response caps) |
|     |       |                                               |
|     |       +---> schemas/ (Pydantic v2 I/O & error models) |
|     |       +---> crs.py   (pyproj transforms & FI bounds)  |
|     |       +---> clients/ (async httpx clients, bounded timeouts) |
|     |               |                                       |
|     +---> resources.py   (fi-geo://crs/reference, sources)  |
|     +---> config.py      (Pydantic Settings from env)       |
+---------------------------+---------------------------------+
                            | HTTPS (httpx.AsyncClient)
                            v
+-------------------------------------------------------------+
|         External Finnish Open Spatial Data APIs             |
|  [NLS] Geocoding API v2 (avoin-paikkatieto.mml.fi)          |
|  [NLS] Geographic Names OGC API Features v1                 |
|  [Metsäkeskus] Open Forest Stands WFS v1                    |
|  [SYKE] INSPIRE Protected Sites / Natura 2000 WFS           |
+-------------------------------------------------------------+
```

---

## 3. Repository & Module Boundaries

Current runtime and test layout:

```text
fi-geo-mcp/
├── AGENTS.md                     # Lean (<150 lines) AI rulebook, stack locks, Makefile & /docs/ routing
├── CLAUDE.md                     # 3-line pointer to AGENTS.md
├── .devcontainer/
│   └── devcontainer.json         # Cursor / VS Code / Claude Code Docker Dev Container
├── docs/
│   ├── PRD.md                    # Vision, personas, MVP scope, non-goals, KPIs
│   ├── COMPLIANCE_LEGAL.md       # CC BY 4.0 attribution, NLS terms, GDPR/zero-PII rules
│   ├── DOMAIN_TAXONOMY.md        # Finnish CRS codes, NLS sources, placeType codes, FI/SV/Saami glossary
│   ├── DOCS_SITE_AND_SEO.md      # Static technical docs landing page (`site/`) + SEO/OG/JSON-LD spec
│   ├── ARCHITECTURE.md           # This file
│   ├── API_SPEC.md               # Shared tool rules, upstream behaviour, error codes
│   ├── SECURITY_AND_THREAT_MODEL.md # Threat table, secret redaction, bounds validation, container hardening
│   ├── TESTING_STRATEGY.md       # Unit, mocked HTTP (respx), and live integration test plan
│   ├── DEVOPS_AND_GIT.md         # 100% Docker-only spec, Dev Container, Makefile, Git/CI rules
│   └── TASKS.md                  # Phased atomic checklist synced across all specs
├── site/                         # Static technical docs landing page (HTML/CSS, SEO, sitemap, OG assets)
├── Dockerfile                    # Multi-stage Python 3.12-slim + pyproj container
├── docker-compose.yml            # Local dev, test, lint, and streamable-http services
├── Makefile                      # 100% Docker-wrapped workflow commands
├── pyproject.toml                # PEP 621 metadata, dependencies, ruff & pytest config
├── .env.example                  # Committed template (no secrets)
├── .gitignore                    # Ignores .env, caches, build artifacts
├── .dockerignore                 # Keeps Docker build context clean
├── .github/
│   └── workflows/
│       └── ci.yml                # Docker-based ruff + pytest CI pipeline
├── src/fi_geo_mcp/
│   ├── server.py, config.py, errors.py, resources.py, crs.py
│   ├── clients/                  # Base client, NLS, Metsäkeskus, SYKE
│   ├── schemas/                  # Shared, CRS, geocoding, names, forestry, environment
│   └── tools/                    # CRS, geocoding, names, forestry, protected areas
└── tests/                        # Unit, mocked provider, transport, docs, and live NLS tests
```

### Module Responsibilities & Rules

| Module | Owns | Must NOT Do |
| :--- | :--- | :--- |
| `config.py` | Reading env vars via `pydantic-settings` (`SecretStr` for `NLS_API_KEY`), defaults for timeouts, base URLs, transport host/port. | Perform network I/O or log raw secret values. |
| `crs.py` | Cached `pyproj.Transformer` instances (`always_xy=True`), Finland bounding-box validation, single-point & bbox conversion. | Make HTTP calls or depend on MCP SDK types. |
| `errors.py` | Typed domain exceptions (`MissingApiKeyError`, `UpstreamAuthError`, `UpstreamRateLimitError`, `UpstreamTimeoutError`, `InvalidCoordinateError`) and conversion to structured MCP error dicts with secret redaction. | Expose raw `NLS_API_KEY` or raw stack traces to clients. |
| `schemas/` | Strict Pydantic v2 input/output models, field validators, JSON Schema descriptions for LLM tool-calling clarity. | Contain HTTP client logic or side effects. |
| `clients/base.py` | Shared async HTTP transport (`httpx.AsyncClient`), timeouts, User-Agent header, HTTP status-to-domain-error mapping, safe URL logging (redacting `api-key` if ever present). | Parse MCP tool arguments or format agent prose. |
| `clients/nls.py` | NLS-specific URL construction, HTTP Basic Auth (`api-key` as username, empty password), and response normalization from NLS Pelias GeoJSON and OGC API Features GeoJSON. | Register MCP tools directly. |
| `tools/` | Thin MCP tool orchestration: validate input -> check bounds -> invoke `crs.py` / `clients/` -> cap result count -> return structured Pydantic output (or structured error payload). | Construct raw URLs or manage global `httpx.AsyncClient` lifecycle. |
| `server.py` | `FiGeoMCPServer` (an SDK `MCPServer` subclass that pins the HTTP transport policy) initialization, lifespan context managing shared `httpx.AsyncClient` and `NLSClient`, tool/resource registration, and transport startup (`stdio` or `streamable-http`). | Hold business logic or coordinate math. |

---

## 4. Coordinate Reference System (CRS) Strategy

Finnish spatial data overwhelmingly uses **ETRS-TM35FIN (`EPSG:3067`)**, whereas global AI agents and GeoJSON defaults use **WGS84 (`EPSG:4326` / `OGC:CRS84`)**.

1. **Explicit Axis Order (`always_xy=True`):**
   - `pyproj.Transformer.from_crs(..., always_xy=True)` is enforced everywhere to eliminate classic `(lat, lon)` vs `(lon, lat)` inversions.
   - Public tool schemas use explicit named fields (`lon`, `lat` for WGS84; `easting`, `northing` for ETRS-TM35FIN) rather than ambiguous positional tuples wherever possible.
2. **Cached Transformers:**
   - `EPSG:4326 -> EPSG:3067` and `EPSG:3067 -> EPSG:4326` transformers are instantiated once via `functools.lru_cache` for sub-millisecond performance and thread safety.
3. **Finland Bounding-Box Sanity Checks:**
   - **WGS84 (ETRS89) Finland Envelope (with coastal/border buffer):**
     - `lon`: `19.0` to `32.0` °E
     - `lat`: `59.0` to `70.5` °N
   - **ETRS-TM35FIN (`EPSG:3067`) Finland Envelope (with buffer):**
     - `easting (E)`: `50_000` to `760_000` m
     - `northing (N)`: `6_580_000` to `7_800_000` m
   - **Behavior:**
     - `transform_coordinates`: Hard-rejects physically impossible coordinates (e.g., `|lat| > 90`, `|lon| > 180`, NaN/Inf). If valid globally but outside the Finland envelope, still computes the transform and attaches a clear `warnings` message explaining reduced accuracy outside Finland.
     - `reverse_geocode_fi` and `query_geographic_names_fi` (when `bbox` is provided): Hard-reject coordinates outside the Finland envelope with a structured `OUT_OF_FINLAND_BOUNDS` error (preventing wasted upstream NLS API calls and catching swapped lat/lon inputs early).

---

## 5. Transport Strategy (`stdio` vs `streamable-http`)

`fi-geo-mcp` uses the official `mcp` Python SDK 2.x (`mcp.server.mcpserver.MCPServer`). SDK 2.x takes transport options in `run()` / `streamable_http_app()` rather than the constructor, so `FiGeoMCPServer` stores them once (`HttpOptions`: stateless, JSON responses, 4 MiB body cap, host/origin allow-lists) and applies them on both paths. Over HTTP it serves the `initialize` handshake for protocol `2024-11-05` … `2025-11-25` and the stateless single-exchange `2026-07-28` protocol (no handshake, no `Mcp-Session-Id`; clients send `MCP-Protocol-Version`, `Mcp-Method` and, for `tools/call`, `Mcp-Name`). Two transports are controlled by `MCP_TRANSPORT`:

| Mode | `MCP_TRANSPORT` | Use Case | Docker Invocation |
| :--- | :--- | :--- | :--- |
| **Stdio (Default)** | `stdio` | Local MCP clients (Claude Desktop, Cursor, Windsurf) spawning the server as a subprocess via `docker run -i --rm`. | `docker compose run --rm -T fi-geo-mcp` (or `docker run -i --rm --env-file .env fi-geo-mcp:dev`) |
| **Streamable HTTP** | `streamable-http` | Long-running containerized service, multi-agent / network clients, or Kubernetes/cloud deployment. | `make run-http` -> listens on `0.0.0.0:8000` inside the container (`/mcp` endpoint); a non-Docker install binds `127.0.0.1` unless `--host` says otherwise |

**Critical `stdio` Discipline:**

- When running in `stdio` mode, **nothing** except JSON-RPC MCP frames may be written to `stdout`.
- All application logging is configured strictly to `stderr` using Python's `logging` module with a secret-redacting filter.

---

## 6. Security, Secrets & Reliability

1. **API Key Handling:**
   - `NLS_API_KEY` is loaded via `pydantic.SecretStr` from the environment (`.env` locally, injected secrets in CI/prod).
   - Authentication to NLS Open APIs uses **HTTP Basic Auth** (`Authorization: Basic base64("<NLS_API_KEY>:")`) by default so the API key never appears in request URLs, proxy logs, or `httpx` exception strings.
   - A defensive log/error sanitizer strips any accidental `api-key=...` query parameter or `Authorization` header before emitting logs or returning tool errors.
   - Pure offline tools (`transform_coordinates`) and static resources (`fi-geo://crs/reference`, `fi-geo://sources`) work **without** `NLS_API_KEY` set; NLS tools return a clear, actionable `MISSING_API_KEY` error if the key is unset.
2. **Upstream Resilience:**
   - Strict `httpx.Timeout` defaults: `connect=5.0s`, `read=15.0s`, `write=5.0s`, `pool=5.0s` (configurable via `NLS_TIMEOUT_SECONDS`).
   - Transient network/5xx errors are surfaced cleanly; `401`/`403`, `429` (preserving `Retry-After` if present), and `5xx` map to deterministic structured error codes (see `docs/API_SPEC.md`).
3. **Context-Window Protection:**
   - All list-returning tools enforce a hard maximum of 25 results (reverse geocoding: 10); upstream properties are normalized before returning to the LLM.
4. **100% Docker-Only Execution:**
   - The container runs as a non-root user (`appuser`) in `Dockerfile`.
   - Zero Python packages or virtualenvs are installed on the host machine; all commands execute via `Makefile` + Docker Compose.

---

## 7. Modular Provider Architecture (NLS, Metsäkeskus & SYKE)

All spatial providers share the same clean extension pattern inside v1:

1. **Client Layer (`src/fi_geo_mcp/clients/`):**
   - `BaseSpatialClient` encapsulates `httpx.AsyncClient`, timeouts, `follow_redirects=False`, error mapping, and pure-Python GeoJSON centroid extraction.
   - `nls.py`, `metsakeskus.py`, and `syke.py` all inherit from `BaseSpatialClient`.
2. **Schema & Tool Layer (`schemas/`, `tools/`):**
   - Each provider has its own schema and tool module (`tools/geocoding.py`, `tools/geographic_names.py`, `tools/forestry.py`, `tools/environment.py`), reusing `schemas/common.py` (`DualCoordinate`, `BBoxInput`) and `crs.py`.
3. **Server Lifespan (`server.py`):**
   - A single shared `httpx.AsyncClient` connection pool is injected into all provider clients via the server lifespan context, with per-request `X-NLS-API-Key` isolation in `streamable-http` mode.
4. **Resources (`resources.py`):**
   - `fi-geo://sources` lists all active providers, endpoints, auth methods, and `CC BY 4.0` attributions in one unified `sources` array.

## 8. Decision Record: Luke MVMI Forest Inventory Access (TASKS 6.10)

**Status: decided (2026-12-08).** `get_forest_inventory_fi` reads the original 16-bit MS-NFI 2023 GeoTIFFs with HTTP Range requests and decodes tiles in pure Python. No raster dependency is added.

| Path | Result |
| --- | --- |
| WMS `GetFeatureInfo` (`kartta.luke.fi/geoserver/MVMI/ows`) | Rejected: every MVMI layer returns `LayerNotQueryable`. |
| WCS 2.0.1 `GetCoverage`, `format=text/plain` (e.g. `MVMI__tilavuus_1923`) | Rejected: the coverage is an 8-bit display pyramid (`swe:interval 0 255`, nil 255), not the 16-bit source. Values are rescaled per layer (species volumes sum to 58-108 more than the total), so they cannot be returned as m³/ha, dm or years. |
| `rasterio` / `tifffile` on the GeoTIFFs | Not needed: adds a heavy native dependency for one fixed file layout. |
| **Chosen:** Range reads of `https://www.nic.funet.fi/index/geodata/luke/vmi/2023/{theme}_vmi1x_1923.tif` (listed in Luke's INSPIRE Atom feed `kartta.luke.fi/inspireatom/MVMI-2023.xml`) | Each file is one nationwide ~1.9 GB little-endian tiled TIFF: 42240 x 73472 px, 16 m, EPSG:3067, origin (57632, 7778304), uint16, LZW without predictor, 512 x 512 tiles. The server answers `Range` with 206. |

How it works (`clients/luke.py`):

- The first 128 KiB of each theme file (IFD, GeoTIFF tags and the tile offset and byte-count tables) is fetched once and cached in memory; the layout is checked (16-bit, one band, LZW, predictor 1, square pixels, tiepoint at the origin) and anything else fails with `UPSTREAM_PARSE_ERROR`.
- For a point, the pixel window (1-9 px) is mapped to tiles; each touched tile is fetched with one Range request (≤ 2 MiB) and LZW-decoded in a worker thread only up to the last needed pixel.
- 14 themes are read per call (land class, FRA class, site main class, site fertility, age, height, diameter, basal area, canopy cover, total and four species volumes): about 15-30 small requests, ~2 s cold and < 1 s once headers are cached.
- Codes 32766 (forestry land without satellite cover) and 32767 (outside forestry land, or outside Finland) are excluded from averages and drive the `status` field.
- Verified live: at three forest points total volume equals the sum of the species volumes within rounding, which the WCS pyramid failed.

If Luke moves the files, update `LUKE_MVMI_BASE_URL`; a newer inventory year needs a new file suffix and reference year.
