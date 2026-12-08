# Changelog

All notable changes to `fi-geo-mcp` are documented in this file.

## [Unreleased]

## [1.5.1] - 2026-12-08

### Added

- **The server sends its logo.** `serverInfo.icons` carries the fi-geo-mcp logo as an embedded PNG, so clients that show server icons (VS Code 1.105 and later) can show it for any install, including the one-click "Install in VS Code" link and `mcp.json` setups that never read the MCP Registry.

### Changed

- GitHub Actions use the Node 24 versions of `checkout` and the Pages actions (`configure-pages` v6, `upload-pages-artifact` v5, `deploy-pages` v5), ahead of the Node 20 removal.

## [1.5.0] - 2026-12-08

### Changed

- **Answers cost about 30% fewer tokens.** The text content of each tool answer, which most clients pass to the model, is now compact JSON instead of indented JSON. The data is the same, and `structuredContent` is unchanged. For example, a 500 m forest-stand query drops from about 5,300 to 3,750 tokens.
- **`around` is now a true radius.** Area tools return only features whose geometry comes within `radius_m` of the point, sorted nearest first, each with `distance_m`. Before, they searched the square centre ± radius, which reaches about 1.41 × radius at the corners. `around.shape: "square"` keeps the old behaviour. Layers fetched without geometry (flood, watercourses, current harvest notices) are filtered on the server with `DWITHIN`; the GTK soil map with an ArcGIS distance query.
- **Heritage results are fairer and de-duplicated.**
  - A site stored as both a point and an area is listed once, with `geometry_kinds`.
  - `limit` is shared round-robin across categories, so one busy category no longer crowds out the rest.
  - New fields `matched_by_category` and `truncated_categories` show where more sites exist.
- `get_site_constraints_fi`: `flood_zone_1_100a` is now `null` (unknown) instead of `false` when no flood hazard map covers the area. When nothing else is found there, `result_status` is `not_mapped`, not `none_found`.
- The soil query now uses EPSG:3067 throughout. Polygon centroids are unchanged.
- **Landing page redesign**, modelled on how widely used MCP servers present themselves:
  - Install comes first: a card beside the headline with a tab for each client (Claude Code, Claude Desktop, VS Code, Cursor, Codex, other) and a copy button on every command.
  - One-click "Install in VS Code" and "Add to Cursor" links.
  - The page says up front that 17 of 23 tools work without a key, and offers a test question to paste.
  - Example questions are grouped by use case in tabs, each with a link to a recorded run.
  - Tools are grouped by toolset, with how to load only the ones a task needs (`FI_GEO_TOOLSETS`).
  - A new "Safety and privacy" section covers what is logged, where keys go and what providers see.
  - Tabs work with the keyboard and find-in-page. Mobile layout is fixed: no sideways scrolling, and a shorter header.
- **HTTP binds to `127.0.0.1` by default.** A `streamable-http` server started outside Docker is no longer reachable from the local network unless you pass `--host 0.0.0.0` or set `MCP_HOST`. The Docker images and `docker compose` still listen on `0.0.0.0`, so published ports work as before.
- Container images upgrade pip to 26.2 or later (fixes known pip advisories). Development uses pytest 9.0.3 or later and pytest-asyncio 1.2 or later.
- `docs/API_SPEC.md` is shorter: field-level contracts now live only in the schemas and the generated tool reference, and the spec keeps the shared rules and each tool's upstream behaviour.

### Added

- **What a result establishes.** All eight area tools return:
  - `result_status`: `found`, `none_found`, `not_mapped`, `partial` or `truncated`.
  - `limitations`: plain statements of what the result does not show, such as unmapped soil, flood maps that do not cover the area, private-forest coverage, failed layers and truncation.
  - `search_area`: the area that was actually searched.
- The server instructions, task prompts and the limits page explain how to read these fields.
- **Setup check:** `fi-geo-mcp --check` prints which tools work with the keys it can see, and which need a key, with where to get it. `get_data_sources_fi` returns the same report as `setup`, for this connection (over HTTP it counts the keys sent in headers).
- **Readable forest codes and data dates.** Metsakeskus stands, harvest notices and key habitats carry labels next to each code (`main_tree_species_label`, `fertility_class_label`, `development_class_label`, `cutting_method_label`, `habitat_type_label` and others) in Finnish and Swedish from the official Metsarekisteri code lists, with English translations. Stands add `measurement_date` (when the stand was inventoried) and `tree_data_date` (the date the tree figures are projected to by growth models).
- **Meaning checks** (`evals/meaning.json`, `make eval-meaning`): 12 realistic calls with assertions about what the answer must say: status, limitations, distances inside the circle, no duplicate heritage sites, labels, and clear missing-key errors. The three offline cases run in `make check`.
- **World Heritage buffer zones are marked.** Heritage results add `buffer_zone`: `true` for a World Heritage buffer zone (suoja-alue), the protected surroundings rather than the site. A limitation says so whenever one is listed.
- `make check` and CI now also run mypy and markdownlint (`make typecheck`, `make lint-docs`).

### Fixed

- **World Heritage records were merged wrongly.** The register reuses one ID for a site and its buffer zone, and for the parts of a serial site. Merging by ID reported Suomenlinna's buffer zone, 166 m from Senaatintori, as the fortress itself, and folded the Struve Geodetic Arc points in Finland into one. They are now separate records.
- The worked examples are re-recorded with the true-radius server. Their maps draw the searched circle, and each answer shows `result_status` and `limitations`. The replay script no longer picks up an NLS key from `.env.local`.
- Site alignment: fact cards, side-by-side code panel headers, the "try this" copy button and the FI/SV header links line up.

## [1.4.0] - 2026-12-08

### Added

- **MCP Registry entry** `io.github.david-adegbola/fi-geo-mcp`: `server.json` (PyPI and GHCR packages, optional keys marked secret), ownership markers in the README and image label, and a release job that publishes it with GitHub OIDC after PyPI and GHCR are live.
- **Agent evaluation set** (`evals/`): 30 realistic questions (three in Finnish or Swedish) with the tool calls they need, covering all 23 tools. `make check` validates every reference call against the published schemas; `make eval-live` runs them against the real providers (31 of 32 calls return data with 1.3.1 and 1.4.0; the Copernicus one is skipped without a key); `make eval-agent` asks Claude each question and scores which tools it called and where.
- **Finnish and Swedish pages** (`site/fi/`, `site/sv/`): a landing page and the worked-examples gallery in each language, generated with the English pages (`make docs`), with `hreflang` links between all versions and decimal commas in the findings. The reference pages stay in English. The translations have not yet been reviewed by native speakers.
- **Documentation map:** a "Documentation" section in the README and `docs/README.md` separate user docs (the site) from maintainer docs (`docs/`). `docs/DEVOPS_AND_GIT.md` gains stability rules: what counts as a patch, minor or major change, and one minor release of deprecation before removal. The site spec now lists the generated pages and where each one comes from.
- **Guides page** (`site/guides.html`): opening `export_fi` output in QGIS and geopandas with the right coordinate system (snippet tested on real exports, in `examples/integrations/`), and hosting one server for a team with per-person keys.
- **`SECURITY.md`** and private vulnerability reporting; the privacy page links to it.
- DOI: the software is archived on Zenodo; concept DOI [10.5281/zenodo.24969296](https://doi.org/10.5281/zenodo.24969296) in the README badge, `CITATION.cff` and the site footer.

## [1.3.1] - 2026-12-08

### Changed

- First release archived on Zenodo, which assigns this and later releases a DOI. No code or interface changes from 1.3.0.

## [1.3.0] - 2026-12-08

### Added

- **Provenance in answers:** every networked tool result carries `provenance` with the server version, retrieval time, source ids and the upstream requests made (URL, status, repeat count; credentials redacted).
- **`response_format`** on every networked tool: `concise` (default) returns a provenance summary; `detailed` adds each upstream request.
- **Toolsets:** `FI_GEO_TOOLSETS` env setting and `?toolsets=` HTTP URL parameter (`core` always on, plus `forest`, `environment`, `property`, `analysis`).
- **Tool reference** (`site/tools.html`): parameters, limits, returned fields and an example call for every tool, generated from the live schemas (`make docs`); a test fails when it is stale.
- **Dataset reference** (`site/datasets.html` and `reference` in `fi-geo://sources`): provider, update cadence, vintage, resolution, CRS and height system, accuracy, known limits and citation text per source, taken from provider documentation; unstated facts are marked as such.
- **Limits, privacy and versioning page** (`site/limits.html`): per-call caps read from the code, upstream quotas, what is logged and sent, key handling, and the Semantic Versioning promise.
- **`CITATION.cff`** for software citation; release notes describe enabling a Zenodo DOI per release.
- **Worked examples** (`site/examples.html`): three recorded key-free runs (plot screening, forest check, flood and weather) with tool calls, summarised and full answers, and SVG maps; `examples/replay.py` re-records them from the live server.

### Fixed

- `fi-geo://sources` now lists `get_site_constraints_fi` under the heritage and key-habitat sources it queries.

## [1.2.0] - 2026-12-08

### Added

- **Point and radius input:** the eight area tools accept `around={x, y, radius_m}` (WGS84 or EPSG:3067, up to 5 km) instead of a bbox.
- **Task prompts (slash commands):** `plot_screening_fi`, `forest_check_fi`, `flood_soil_check_fi` and `property_map_fi`.
- **One-click installs:** Claude Desktop extension (`fi-geo-mcp.mcpb`, uv runtime, optional masked NLS key setting) attached to each GitHub Release, plus VS Code and Cursor install links.
- **Docs site:** "Start in 5 minutes" quickstart with a verified test question, task-grouped example gallery and a plain-language glossary.

### Fixed

- `query_soil_fi` now uses GTK's ArcGIS REST endpoint: true geometry intersection (the WFS matched on envelopes and returned polygons outside the area) and bounded payloads (central Helsinki returned a ~10 MB sea polygon and failed). Unmapped built-up land is classed `unmapped`; centroids are omitted for polygons over 25 km².
- `query_heritage_sites_fi` and the heritage layer of `get_site_constraints_fi` keep only features that intersect the area (the Museovirasto server returned sites kilometres away), retry a layer that fails with HTTP 400 without `count`, and skip a still-failing layer with a warning instead of failing.
- An unset MCP Bundle key placeholder (`${user_config.nls_api_key}`) is treated as no key; the missing-key message no longer assumes a `.env` file.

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
