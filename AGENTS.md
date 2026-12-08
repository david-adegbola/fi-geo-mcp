# AGENTS.md — `fi-geo-mcp` Rulebook

Lean operational index for AI coding agents (Claude Code, Cursor, Windsurf). Read only the `docs/` files needed for your current task.

---

## 1. Hard Bans (Non-Negotiable)

- **100% Docker-Only:** NEVER install or run `python`, `pip`, `uv`, `pytest`, `ruff`, or `mypy` directly on the host machine. Always execute via `Makefile` / `docker compose`.
- **Zero Secret Leakage:** NEVER hardcode, commit, log, or return `NLS_API_KEY`. Always use `pydantic.SecretStr` and HTTP Basic Auth headers (never URL query strings).
- **Zero `stdout` Pollution:** In `stdio` MCP mode, `stdout` is strictly reserved for JSON-RPC frames. NEVER use `print()` in `src/`; route all logging to `sys.stderr`.
- **No Unbounded Queries:** Every list tool MUST enforce `limit` caps (`<= 25` search/places, `<= 10` reverse) and reject unfiltered full-register scans.
- **No Git Shortcuts:** NEVER use `--no-verify` or force-push `main`. One atomic Conventional Commit per `docs/TASKS.md` item with `make check` green.

---

## 2. Locked Tech Stack

- **Runtime:** Python `3.12-slim` inside Docker (non-root `appuser`).
- **MCP SDK:** Official `mcp>=2.3.0,<3.0.0` (`MCPServer`, subclassed as `FiGeoMCPServer` to pin the HTTP policy), protocol `2024-11-05` … `2026-07-28`; transports: `stdio` (default) & stateless `streamable-http`.
- **HTTP / Validation / Auth / CRS:** `httpx`, `pydantic` v2, `pydantic-settings`, `PyJWT` RS256 validation, `pyproj` (`always_xy=True`), `shapely` 2.x (fixed geometry operations only, never user-supplied code).
- **Testing & Linting:** `pytest`, `pytest-asyncio`, `respx`, `ruff` (line length 100).
- **Upstream APIs (v1):** NLS Geocoding API v2 (`/geocoding/v2/pelias/`), NLS Geographic Names OGC API Features v1 (`/geographic-names/features/v1/collections/places/items`), Metsäkeskus Forest Stands WFS v1 (`/rajapinnat/v1/stand/ows`) & Forest-Use Declarations WFS v1 (`/rajapinnat/v1/forestusedeclaration/ows`) & Habitats WFS v1 (`/rajapinnat/v1/habitat/ows`), SYKE Protected Sites WFS (`/geoserver/inspire_ps/wfs`) & Groundwater WFS (`/geoserver/inspire_ge/wfs`) & Flood Hazard WFS (`/geoserver/inspire_nz/wfs`) & Hydrography WFS (`/geoserver/inspire_hy/wfs`), Museovirasto Protected Sites WFS (`/geoserver/rajapinta_suojellut/wfs`), FMI Open Data WFS stored queries (`opendata.fmi.fi/wfs`), avoindata.suomi.fi CKAN (`/data/api/3/action/package_search`), GTK Maaperä ArcGIS REST (`gtkdata.gtk.fi/arcgis/rest/services/Rajapinnat/GTK_Maapera_WFS/MapServer`), NLS Cadastral open parcels OGC API Features v3 (`/kiinteisto-avoin/simple-features/v3/collections/PalstanSijaintitiedot/items`), NLS 2 m elevation model WCS 2.0.1 (`avoin-karttakuva.maanmittauslaitos.fi/ortokuvat-ja-korkeusmallit/wcs/v2`, `korkeusmalli_2m`, `text/plain`), Copernicus Data Space Statistical API (`sh.dataspace.copernicus.eu/api/v1/statistics`, caller-supplied OAuth client only), Luke MS-NFI 2023 GeoTIFFs (`www.nic.funet.fi/index/geodata/luke/vmi/2023/`, HTTP Range reads, built-in LZW decoder; no raster library).

---

## 3. Verbatim `Makefile` Commands (Inside Docker)

```bash
make build             # Build Docker dev image
make build-runtime     # Build hardened production runtime image
make lint              # ruff check + ruff format --check
make format            # ruff auto-fix + format
make test              # Offline unit + respx mocked tests
make test-integration  # Live NLS API tests (requires NLS_API_KEY in .env)
make check             # Full quality gate (lint + test)
make run               # Run MCP server over stdio (default)
make run-http          # Run MCP server over streamable-http (:8000)
make run-prod          # Run Auth0-protected production runtime on localhost:8000 (private; reverse proxy supplies TLS/rate limits)
make stop-prod         # Stop the private production runtime
make shell             # Interactive bash shell inside container
```

---

## 4. Conflict-Resolution Rules (Single Source of Truth)

If two documents ever disagree, the higher-authority spec wins:

1. **Tool Contracts & Error Codes:** `docs/API_SPEC.md` wins for rules and upstream behaviour; field-level contracts live in `src/fi_geo_mcp/schemas/` (published as the generated `site/tools.html`).
2. **Licensing, Attribution (`CC BY 4.0`) & Privacy:** `docs/COMPLIANCE_LEGAL.md` wins.
3. **CRS Codes, Bounds, Axis Order & NLS Slugs:** `docs/DOMAIN_TAXONOMY.md` wins.
4. **Security, Secret Redaction & Validation Rules:** `docs/SECURITY_AND_THREAT_MODEL.md` wins.
5. **Docker, Makefile, Git & CI Rules:** `docs/DEVOPS_AND_GIT.md` wins.
6. **Docs Landing Page (`site/`), CSS Tokens & SEO:** `docs/DOCS_SITE_AND_SEO.md` wins.

---

## 5. Progressive-Disclosure Routing Index (`docs/`)

| When working on... | Read ONLY these files |
| :--- | :--- |
| Product scope, personas, KPIs, non-goals | `docs/PRD.md` |
| CRS transforms, Finland bounds, NLS slugs, FI/SV/Saami terms | `docs/DOMAIN_TAXONOMY.md` |
| Attribution (`CC BY 4.0`), NLS API terms, GDPR/logging | `docs/COMPLIANCE_LEGAL.md` |
| Static docs landing page (`site/`), CSS tokens, SEO, OG, JSON-LD | `docs/DOCS_SITE_AND_SEO.md` |
| Module boundaries, transport strategy, NLS/Metsäkeskus/SYKE clients | `docs/ARCHITECTURE.md` |
| MCP tools, resources, error codes, upstream behaviour (I/O models: `src/fi_geo_mcp/schemas/`) | `docs/API_SPEC.md` |
| Threat model, Basic Auth, secret redaction, `httpx` safety | `docs/SECURITY_AND_THREAT_MODEL.md` |
| Reference cities, `respx` mocks, integration tests | `docs/TESTING_STRATEGY.md` |
| Docker, Dev Container, Makefile, Git commits, CI | `docs/DEVOPS_AND_GIT.md` |
| Next atomic task & phase checklist | `docs/TASKS.md` |
