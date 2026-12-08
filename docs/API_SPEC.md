# API Specification — `fi-geo-mcp`

The rules behind the MCP tools, resources, prompts and error contract. **Exact parameters,
limits and output fields for every tool are generated from the Pydantic schemas** in
`src/fi_geo_mcp/schemas/` into [`site/tools.html`](../site/tools.html) (`make docs`; a test
fails when the page is stale). This file records what the schemas do not show: conventions,
upstream mappings, quirks and deliberate deviations. When it disagrees with a schema, fix
whichever is wrong in the same change.

---

## 1. Conventions

### 1.1 Coordinates

`SupportedCRS = Literal["EPSG:4326", "EPSG:3067"]`. Axis order is always `x` first: longitude
or easting. `EPSG:4326` is WGS 84 in degrees; `EPSG:3067` is ETRS89 / TM35FIN in metres. Every
returned location is a `DualCoordinate` (`wgs84 {lon, lat}` and `etrs_tm35fin {easting,
northing}`). WGS84 values are rounded to 6 decimals, TM35FIN to 3. Points and boxes are checked
against the Finland envelope before any request; likely swapped latitude and longitude are
reported as `INVALID_COORDINATES` or `OUT_OF_FINLAND_BOUNDS` with a hint.

### 1.2 Area input (`bbox` or `around`)

The eight area tools (`query_forest_stands_fi`, `query_harvest_notices_fi`,
`query_key_habitats_fi`, `query_protected_areas_fi`, `query_heritage_sites_fi`,
`query_soil_fi`, `query_groundwater_flood_fi`, `get_site_constraints_fi`) inherit `AreaInput`:
exactly one of `bbox` or `around`, otherwise `INVALID_INPUT`.

- `around` is `{x, y, crs, radius_m (1-5000, default 500), shape}`. With `shape: "circle"`
  (default) a feature counts only if some part of its geometry lies within `radius_m` of the
  point; results are sorted nearest first and carry `distance_m`. `shape: "square"` searches
  the square centre ± `radius_m` (up to about 1.41 × radius at the corners), the behaviour
  before 1.5, and returns no distances.
- The envelope of the circle is always sent upstream. Layers fetched with geometry are then
  filtered locally from up to 100 candidates (`CIRCLE_CANDIDATES`); GeoServer layers fetched
  without geometry use `DWITHIN(geom, POINT(e n), r, meters)` in `CQL_FILTER`; the GTK soil
  service uses an ArcGIS point query with `distance` in metres.
- `bbox` is searched as given, after transformation to EPSG:3067.

### 1.3 Area results

Every area tool returns, besides its data:

| Field | Meaning |
| --- | --- |
| `result_status` | `found`, `none_found` (the source covers the area and has nothing there), `not_mapped` (the source has no data there, so the answer is unknown), `partial` (a layer failed) or `truncated` (more matched than were returned). Precedence: partial > truncated > not_mapped > found / none_found. |
| `limitations` | Plain statements of what the result does not show: the searched area, failed layers, truncation, unmapped soil, missing flood maps, private-forest coverage. |
| `search_area` | `shape` (`circle` or `bbox`), `centre`, `radius_m` (including any buffer) and `bbox_tm35fin`. |

Agents must not report `not_mapped` or `partial` as absence. The server instructions and task
prompts say so.

### 1.4 Provenance (networked tools)

Every tool that queries an upstream service returns `provenance` (offline tools do not):
`server_version`, `retrieved_at` (UTC, ISO 8601), `sources` (ids from `fi-geo://sources`),
`request_count`, and `requests[]` only with `response_format: "detailed"` (each distinct
request's `source_id`, `operation`, `method`, full `url`, `status` and repeat `count`).
`response_format` (`concise` default, or `detailed`) changes nothing else. Request URLs never
contain credentials: keys travel in headers, and any `api-key` query value or configured secret
is replaced with `[REDACTED]`. Response bodies are not recorded.

### 1.5 Toolsets

| Toolset | Tools |
| --- | --- |
| `core` (always on) | `geocode_place_fi`, `reverse_geocode_fi`, `query_geographic_names_fi`, `transform_coordinates`, `get_crs_reference_fi`, `get_data_sources_fi`, `search_datasets_fi` |
| `forest` | `query_forest_stands_fi`, `query_harvest_notices_fi`, `query_key_habitats_fi`, `get_forest_inventory_fi`, `get_vegetation_index_fi` |
| `environment` | `get_site_constraints_fi`, `query_protected_areas_fi`, `query_heritage_sites_fi`, `query_soil_fi`, `query_groundwater_flood_fi`, `get_ground_conditions_fi` |
| `property` | `lookup_property_fi`, `get_terrain_fi` |
| `analysis` | `run_geo_operation_fi`, `render_map_fi`, `export_fi` |

`FI_GEO_TOOLSETS` (comma-separated, or `all`) limits the tools registered at startup; an unknown
name stops the server. Over streamable HTTP, `?toolsets=` on the MCP URL narrows `tools/list`
for that connection and refuses calls to hidden tools; unknown names there are ignored.

### 1.6 Errors (`errors.py`)

Tools never raise stack traces. A failure is an MCP error result (`isError: true`) whose text is
a `ToolErrorResponse` JSON object: `error` (code below), `message` (actionable, never contains
secrets) and optional `details` (for example `retry_after_seconds`, `upstream_status`).

| Condition | `error` | Agent guidance |
| :--- | :--- | :--- |
| Schema validation failure | `INVALID_INPUT` | Fix the parameters and retry. |
| Impossible coordinates (`\|lat\| > 90`, `\|lon\| > 180`, NaN) | `INVALID_COORDINATES` | Check axis order and values. |
| Coordinates outside the Finland envelope | `OUT_OF_FINLAND_BOUNDS` | Check the location; the hint flags swapped axes. |
| NLS key or Copernicus client not supplied | `MISSING_API_KEY` | Tell the user how to get the free key; other tools keep working. |
| Upstream `401` / `403` | `UPSTREAM_AUTH_ERROR` | The key is invalid, expired or lacks access. |
| Upstream `429` | `UPSTREAM_RATE_LIMITED` | Back off; `retry_after_seconds` when given. |
| Timeout | `UPSTREAM_TIMEOUT` | Retry, or narrow the area or limit. |
| Other non-2xx | `UPSTREAM_HTTP_ERROR` | The provider is unavailable (`upstream_status`). |
| Malformed upstream body | `UPSTREAM_PARSE_ERROR` | Report a provider format change. |
| Upstream body over 8 MiB | `UPSTREAM_RESPONSE_TOO_LARGE` | Narrow the area or lower the limit. |

Multi-layer tools return the layers that worked, name the failed ones in `warnings`, set
`result_status: "partial"`, and fail only when every layer fails.

### 1.7 Streamable HTTP authentication

With `MCP_AUTH_REQUIRED=true`, streamable HTTP requires an Auth0 RS256 access token whose issuer
is `AUTH0_ISSUER_URL` and whose audience includes `AUTH0_AUDIENCE`. `AUTH0_AUDIENCE` must equal
`MCP_RESOURCE_URL` (clients send it as the RFC 8707 `resource`); the server refuses to start
otherwise. Requests without a valid token get `401`. stdio does not use bearer authentication.
Auth0 is separate from the caller's `X-NLS-API-Key`. VS Code Copilot uses a pre-registered
Auth0 Native application (public client ID in `oauthClientId`, no client secret).
Browser-hosted clients are not supported: `/mcp` serves no CORS headers. Rate limiting and TLS
are the reverse proxy's job (`docs/DEPLOYMENT_HANDOFF.md`).

### 1.8 Tool naming

`snake_case`, verb first, `_fi` suffix: `query_…_fi` for capped feature lists, `get_…_fi` for a
summary of a point or small area, an action verb for lookups and computations
(`geocode_place_fi`, `lookup_property_fi`, `run_geo_operation_fi`). `transform_coordinates`
predates the rule and keeps its name. Renaming a published tool is a breaking change: only in an
announced major release.

---

## 2. Tools: upstream mappings and behaviour

### Locate (NLS; caller's key, sent as HTTP Basic auth with the key as user name)

- **`transform_coordinates`** (offline): one `point` or `bbox` between the two CRSs. Boxes use
  `pyproj` `transform_bounds(densify_pts=21)` so curved edges stay enclosed. Warns, without
  failing, when the input lies outside Finland or source and target are the same.
- **`geocode_place_fi`**: `GET /geocoding/v2/pelias/search`, `text` (with `region` appended as
  context), `size` 1-25, `lang`, optional `sources`. `bbox` restricts strictly; `near` only
  ranks. Returns match confidence and an ambiguity flag.
- **`reverse_geocode_fi`**: `GET /geocoding/v2/pelias/reverse`, `size` 1-10,
  `boundary.circle.radius` 0.05-20 km. EPSG:3067 input is converted locally first.
- **`query_geographic_names_fi`**: `GET /geographic-names/features/v1/collections/places/items`,
  `name.spelling`, WGS84 `bbox`, `placeType`, `limit` 1-25. At least one of `name`, `bbox` or
  `place_type` is required, so the 800 000-name register is never scanned whole.

### Forest

- **`query_forest_stands_fi`**: Metsäkeskus `v1:stand` WFS in EPSG:3067. Private forests only.
  Codes come with `{fi, sv, en}` labels from the Metsärekisteri code lists (`forest_codes.py`;
  English is our translation). `measurement_date` is the inventory date, `tree_data_date` the
  date growth models project the tree figures to.
- **`query_harvest_notices_fi`**: `v1:forestusedeclaration`, newest first by
  `DECLARATIONARRIVALDATE`; `current_only` (default) adds `VALID_NOW=1` to `CQL_FILTER`, so
  circles use `DWITHIN` and keep the upstream order.
- **`query_key_habitats_fi`**: `v1:habitat` (valuable forest habitats), with labels for habitat
  type, subtype, cutting restriction and main species.
- **`get_forest_inventory_fi`**: Luke MS-NFI 2023 GeoTIFFs read with HTTP Range requests and a
  built-in LZW decoder (`docs/ARCHITECTURE.md` §8). A 1-9 pixel window of 16 m pixels; codes
  32766 and 32767 are excluded; `status` says when the point is not forestry land.
- **`get_vegetation_index_fi`**: the caller's Copernicus Data Space OAuth client
  (`X-Copernicus-Client-Id` / `-Secret` headers, or `COPERNICUS_CLIENT_ID` / `_SECRET` in stdio;
  missing gives `MISSING_API_KEY` before any request). Token per call from
  `identity.dataspace.copernicus.eu`, then the Statistical API on `sentinel-2-l2a` at 10 m with
  NDVI = (B08−B04)/(B08+B04) and SCL 3, 8-11 masked. Costs processing units from the caller's
  account; tested with mocks only.

### Environment

- **`query_protected_areas_fi`**: SYKE INSPIRE Protected Sites WFS, each layer (Natura 2000
  SAC/SPA/SCI, wilderness, state and private reserves) queried separately, merged nearest first.
- **`query_heritage_sites_fi`**: Museovirasto `rajapinta_suojellut` area, line and point layers
  for the requested categories, concurrently. The server's bbox filter returns features
  kilometres away, so each layer fetches up to 200 candidates and keeps those whose geometry is
  in the search area. A site stored as several geometry kinds is listed once
  (`geometry_kinds`). `limit` is shared round-robin across categories; `matched_by_category`
  and `truncated_categories` show where more exist. A layer answering `400` (invalid source
  polygons with `count` and `bbox`) is retried without `count`.
- **`query_soil_fi`**: GTK superficial deposits over ArcGIS REST, layer 49 (1:200 000,
  nationwide, default) or 44 (1:20 000, not nationwide), in EPSG:3067. Step 1, attributes only:
  a point with `distance` in metres for circles, an envelope otherwise. Step 2, geometry
  simplified to 10 m by `objectIds`, only for polygons up to 25 km², for centroids and
  distances. The service's WFS facade matched envelopes and once returned the whole Gulf of
  Finland; `resultRecordCount` breaks the 1:20 000 layer, so rows are cut locally. Code prefixes
  give `surface_soil_class` / `base_soil_class`; `195602` is unmapped (kartoittamaton), so an
  area that is all unmapped is `not_mapped`.
- **`query_groundwater_flood_fi`**: SYKE GeoServer in EPSG:3067, all layers concurrently.
  Groundwater: `inspire_ge:GE.Groundwaterbody`. Flood: the mapped-area layers
  (`NZ.Tulvavaarakartoitetut_alueet_{Vesistotulva,Meritulva}`) say whether a hazard map exists
  (absent means unknown, not safe); zone layers `NZ.Tulvavaaravyohykkeet_*_1_{20,100,1000}a`
  are queried attributes-only with `syvsuojluokka_id BETWEEN 1 AND 11` (depths, deepest first)
  and `= 12` (behind permanent defences); `NZ.Merkittavat_tulvariskialueet` gives significant
  flood-risk areas.
- **`get_site_constraints_fi`**: seven layers at once, reusing the clients above, plus SYKE
  watercourses (`inspire_hy:HY.Network.WatercourseLink`, attributes only). `buffer_m` (0-2000)
  grows the circle's radius or the bbox on every side. `flags` are true, false, or null when a
  layer failed or, for flood, when no hazard map covers the area; an empty area with no flood
  map is `not_mapped`. A screening aid, not a legal determination.
- **`get_ground_conditions_fi`**: FMI open data WFS stored queries:
  `fmi::observations::weather::daily::simple` from the nearest station (search widened once if
  empty) and `fmi::forecast::harmonie::surface::point::simple` for 48 h. FMI's `-1` for snow and
  rain means none and is reported as 0. FMI publishes no soil-frost observations. Responses are
  XML; documents with a DTD are rejected.
- **`search_datasets_fi`**: avoindata.suomi.fi CKAN `package_search`. Metadata only: never fetches
  dataset contents or follows resource URLs.

### Property (NLS; caller's key)

- **`lookup_property_fi`**: `kiinteisto-avoin/simple-features/v3/collections/PalstanSijaintitiedot/items`
  in EPSG:3067, by `kiinteistotunnus` (hyphenated or 14 digits, validated) or by the parcel
  covering a point (±1 m bbox, then all parcels of that property). No owner, valuation or
  building data: none is in the open service.
- **`get_terrain_fi`**: WCS 2.0.1 `GetCoverage`, `korkeusmalli_2m`, `text/plain` ASCII grid,
  N2000 heights. A point uses a 40 m window (bilinear height, least-squares slope and aspect);
  an area up to 10 km a side uses the finest of 2-64 m cells giving ≤ 200 cells a side
  (`scaleFactor` 1/2ⁿ only; other factors duplicate values). No raw raster is returned.

### Analysis (offline, `openWorldHint: false`)

- **`run_geo_operation_fi`**: area, length, distance, buffer, intersection with shapely 2.x in
  EPSG:3067; invalid polygons repaired with `make_valid` and noted. At most 5000 vertices. Never
  evaluates expressions or code.
- **`render_map_fi`**: a standalone SVG (not PNG: no raster dependency) of up to 500 features and
  20 000 vertices, drawn in TM35FIN with labels, scale bar, north arrow and attributions; all
  text XML-escaped; output ≤ 2 MiB.
- **`export_fi`**: GeoJSON (RFC 7946) or CSV with a `geometry_wkt` column. CSV cells starting
  with `= + - @`, tab or CR are prefixed with `'` against formula injection. Not GeoPackage: a
  binary file over MCP would need base64 resources. Output ≤ 2 MiB.

### Resource fallbacks

`get_crs_reference_fi` and `get_data_sources_fi` return the two resources below for clients
without resource support. `get_data_sources_fi` adds `setup`: which tools work with the
credentials this connection has, and how to get the missing ones (the same report as
`fi-geo-mcp --check`).

---

## 3. Resources

- **`fi-geo://crs/reference`** (`application/json`, offline): both CRSs with axis order, units
  and Finland bounds, and a note on the GK zones `EPSG:3873`-`3885`.
- **`fi-geo://sources`** (`application/json`): every upstream service with its base URL,
  authentication, licence, required attribution and reference facts (vintage, resolution,
  accuracy, limits). Generated from `catalogue.py`; rendered as `site/datasets.html`.

## 4. Prompts

Plain-text task recipes in `src/fi_geo_mcp/prompts.py`, shown by clients as slash commands. Each
names only real tools, tells the agent to carry on when a key is missing, to treat `not_mapped`
and `partial` as unknown, and to end with the tools' attribution strings. Radii are clamped to
the 1-5000 m range of `around`.

| Prompt | Arguments | Tools it chains |
| --- | --- | --- |
| `site_spatial_brief_fi` | `location`, `radius_km` (1.0) | geocode or reverse geocode, `get_site_constraints_fi`, `query_soil_fi`, forest stands and inventory, terrain, property, place names |
| `plot_screening_fi` | `location`, `radius_m` (300) | `get_site_constraints_fi`, `query_soil_fi`, `get_terrain_fi`, `lookup_property_fi` |
| `forest_check_fi` | `location`, `radius_m` (500) | `query_forest_stands_fi`, `get_forest_inventory_fi`, `query_key_habitats_fi`, `query_harvest_notices_fi`, `query_protected_areas_fi` |
| `flood_soil_check_fi` | `location`, `radius_m` (300) | `query_groundwater_flood_fi`, `query_soil_fi`, `get_terrain_fi`, `get_ground_conditions_fi` |
| `property_map_fi` | `property_id` | `lookup_property_fi`, `get_site_constraints_fi`, `query_soil_fi`, `render_map_fi`, `export_fi` |

Without an NLS key, a place-name `location` cannot be geocoded; the prompt tells the agent to
ask for coordinates rather than guess.
