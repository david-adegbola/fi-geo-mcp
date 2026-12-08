# API Specification — `fi-geo-mcp` (v1)

This document defines the exact MCP tools, read-only MCP resources, Pydantic v2 input/output schemas, upstream NLS endpoint mappings, and structured error contracts for `fi-geo-mcp` v1.

---

## 1. Conventions & Shared Schemas (`schemas/common.py`)

### 1.1 Supported CRS Identifiers
```python
from typing import Literal

SupportedCRS = Literal["EPSG:4326", "EPSG:3067"]
```
- `EPSG:4326` — WGS 84 geographic coordinates (`lon` in decimal degrees east, `lat` in decimal degrees north).
- `EPSG:3067` — ETRS89 / TM35FIN projected coordinates (`easting` in meters, `northing` in meters).

### 1.2 Shared Models
```python
from pydantic import BaseModel, Field


class WGS84Point(BaseModel):
    lon: float = Field(..., description="Longitude in decimal degrees (WGS84, EPSG:4326).")
    lat: float = Field(..., description="Latitude in decimal degrees (WGS84, EPSG:4326).")


class TM35FINPoint(BaseModel):
    easting: float = Field(..., description="Easting (E) in meters (ETRS-TM35FIN, EPSG:3067).")
    northing: float = Field(..., description="Northing (N) in meters (ETRS-TM35FIN, EPSG:3067).")


class DualCoordinate(BaseModel):
    wgs84: WGS84Point
    etrs_tm35fin: TM35FINPoint


class BBoxInput(BaseModel):
    min_x: float = Field(..., description="Minimum X (lon for EPSG:4326, easting for EPSG:3067).")
    min_y: float = Field(..., description="Minimum Y (lat for EPSG:4326, northing for EPSG:3067).")
    max_x: float = Field(..., description="Maximum X (lon for EPSG:4326, easting for EPSG:3067).")
    max_y: float = Field(..., description="Maximum Y (lat for EPSG:4326, northing for EPSG:3067).")
    crs: SupportedCRS = Field(default="EPSG:4326", description="CRS of the bounding box.")


class AroundPoint(BaseModel):
    x: float          # lon (EPSG:4326) or easting (EPSG:3067)
    y: float          # lat (EPSG:4326) or northing (EPSG:3067)
    crs: SupportedCRS = "EPSG:4326"
    radius_m: float = Field(default=500, gt=0, le=5000)


class AreaInput(BaseModel):
    bbox: BBoxInput | None = None
    around: AroundPoint | None = None
```

**Area input (`bbox` or `around`).** The eight area tools (`query_forest_stands_fi`, `query_harvest_notices_fi`, `query_key_habitats_fi`, `query_protected_areas_fi`, `query_heritage_sites_fi`, `query_soil_fi`, `query_groundwater_flood_fi`, `get_site_constraints_fi`) inherit `AreaInput`: give exactly one of `bbox` or `around`, otherwise `INVALID_INPUT`. `around` becomes the EPSG:3067 square `(x ± radius_m, y ± radius_m)` before the request, so a 500 m radius searches a 1 km × 1 km square. A WGS84 point outside valid longitude/latitude ranges (often swapped axes) is rejected; a square outside Finland fails the usual Finland bounds check.

### 1.2a Provenance (networked tools)

Every tool that queries an upstream service returns a `provenance` object alongside its data
(offline tools do not). It is filled by the server for each call and records what was asked of
whom, so an answer can be cited or repeated:

| Field | Meaning |
|---|---|
| `server_version` | `fi-geo-mcp` version that produced the result |
| `retrieved_at` | UTC time the call started, ISO 8601 (`2026-12-08T08:24:03Z`) |
| `sources` | Source ids used, as listed in `fi-geo://sources` |
| `request_count` | Upstream HTTP requests made |
| `requests[]` | Only with `response_format: "detailed"`; otherwise `null`. One entry per distinct upstream request: `source_id`, `operation`, `method`, `url` (full query string), `status`, `count` (identical repeats, e.g. raster range reads) |

Every networked tool accepts an extra `response_format` parameter (`"concise"`, the default, or
`"detailed"`). It only changes `provenance`: a site-constraints call makes about 25 upstream
requests, and listing them would multiply the answer size.

Request URLs never contain credentials: NLS keys travel in the Authorization header, and any
`api-key` query value or configured secret is replaced with `[REDACTED]`. Response bodies are not
recorded.

### 1.2b Toolsets

| Toolset | Tools |
|---|---|
| `core` (always on) | `geocode_place_fi`, `reverse_geocode_fi`, `query_geographic_names_fi`, `transform_coordinates`, `get_crs_reference_fi`, `get_data_sources_fi`, `search_datasets_fi` |
| `forest` | `query_forest_stands_fi`, `query_harvest_notices_fi`, `query_key_habitats_fi`, `get_forest_inventory_fi`, `get_vegetation_index_fi` |
| `environment` | `get_site_constraints_fi`, `query_protected_areas_fi`, `query_heritage_sites_fi`, `query_soil_fi`, `query_groundwater_flood_fi`, `get_ground_conditions_fi` |
| `property` | `lookup_property_fi`, `get_terrain_fi` |
| `analysis` | `run_geo_operation_fi`, `render_map_fi`, `export_fi` |

`FI_GEO_TOOLSETS` (comma-separated, or `all`) limits the tools registered at startup; an unknown
name stops the server with an error. Over streamable HTTP, `?toolsets=` on the MCP URL narrows
`tools/list` for that connection and refuses calls to hidden tools; unknown names there are
ignored. Both apply together.

### 1.3 Structured Error Contract (`errors.py`)
All MCP tools catch known validation, configuration, and upstream HTTP errors and return a consistent structured JSON error response (with MCP `isError=True` via the SDK's `ToolError` handling or structured error payload) so agents can recover or prompt the user cleanly without stack traces or secret leakage.

```python
ErrorCode = Literal[
    "INVALID_INPUT",
    "INVALID_COORDINATES",
    "OUT_OF_FINLAND_BOUNDS",
    "MISSING_API_KEY",
    "UPSTREAM_AUTH_ERROR",
    "UPSTREAM_RATE_LIMITED",
    "UPSTREAM_TIMEOUT",
    "UPSTREAM_HTTP_ERROR",
    "UPSTREAM_PARSE_ERROR",
    "UPSTREAM_RESPONSE_TOO_LARGE",
]


class ToolErrorResponse(BaseModel):
    error: ErrorCode = Field(..., description="Machine-readable error code.")
    message: str = Field(..., description="Concise, actionable error message (never contains secrets).")
    details: dict[str, str | int | float | None] | None = Field(
        default=None,
        description="Optional structured context (e.g., retry_after_seconds, upstream_status).",
    )
```

| Upstream / Internal Condition | `error` Code | Actionable Agent Guidance |
| :--- | :--- | :--- |
| Pydantic validation failure (e.g. `min_x >= max_x`, empty query) | `INVALID_INPUT` | Fix parameter values and retry. |
| Impossible coordinates (`\|lat\| > 90`, `\|lon\| > 180`, NaN) | `INVALID_COORDINATES` | Check axis order (`lon` vs `lat`) and numeric values. |
| Coordinates outside Finland envelope on FI-only NLS queries | `OUT_OF_FINLAND_BOUNDS` | Verify coordinates are in Finland (hint if lat/lon appear swapped). |
| `NLS_API_KEY` not configured in environment | `MISSING_API_KEY` | Inform user to set `NLS_API_KEY` in `.env` (obtainable free via NLS OmaTili). |
| Upstream HTTP `401` or `403` | `UPSTREAM_AUTH_ERROR` | Inform user their `NLS_API_KEY` is invalid, expired, or lacks permissions. |
| Upstream HTTP `429` | `UPSTREAM_RATE_LIMITED` | Back off; include `retry_after_seconds` in `details` when provided. |
| `httpx.TimeoutException` | `UPSTREAM_TIMEOUT` | Retry or narrow bounding box / limit. |
| Upstream HTTP `5xx` or other non-2xx | `UPSTREAM_HTTP_ERROR` | Report spatial API unavailability (`upstream_status` in `details`). |
| Unexpected/malformed JSON from upstream | `UPSTREAM_PARSE_ERROR` | Report upstream schema mismatch. |
| Upstream JSON response exceeds 8 MiB | `UPSTREAM_RESPONSE_TOO_LARGE` | Narrow the bounding box or reduce the result limit. |

### 1.4 Streamable HTTP Authentication

When `MCP_AUTH_REQUIRED=true`, Streamable HTTP requires an Auth0 RS256 access token:
- The token issuer must match `AUTH0_ISSUER_URL`, and its audience must include `AUTH0_AUDIENCE`.
- The MCP protected resource URL is advertised using `MCP_RESOURCE_URL`. `AUTH0_AUDIENCE` must equal it, because MCP clients send it as the RFC 8707 `resource` parameter; the server refuses to start otherwise and rejects tokens issued for any other resource.
- Requests without a valid bearer token receive HTTP `401`; local `stdio` mode does not use HTTP bearer authentication.
- Auth0 authentication is separate from the optional per-request `X-NLS-API-Key`, which remains the caller's NLS credential.
- For VS Code Copilot, use a pre-registered Auth0 Native application and provide its public client ID via Copilot's `oauthClientId` field. Register the documented VS Code redirect URI in Auth0. Browser-hosted clients (for example vscode.dev) are not supported: `/mcp` serves no CORS headers.

### 1.5 Tool Naming

Tool names are `snake_case`, start with a verb, and end with `_fi` so they stay unambiguous when several geospatial MCP servers are loaded together:

| Prefix | Use for | Examples |
| :--- | :--- | :--- |
| `query_…_fi` | Capped lists of features within a bbox or filter | `query_forest_stands_fi`, `query_harvest_notices_fi` |
| `get_…_fi` | A summary or statistics for a point or small area | `get_terrain_fi`, `get_site_constraints_fi` |
| Action verb | Lookups, conversions, and computations | `geocode_place_fi`, `reverse_geocode_fi`, `lookup_property_fi`, `run_geo_operation_fi` |

- `transform_coordinates` predates this rule and keeps its name; do not add `_fi` to it.
- Renaming a published tool is a breaking change for every client. Do it only as a deliberate, announced breaking release, never as part of another task.
- Thematic groups (Locate, Forest, Context, Analyse, Output) organise documentation only; they never appear in tool names.

---

## 2. MCP Tools (v1)

### Tool 1: `transform_coordinates`

**Docstring (exposed to LLM):**
> Transform a single coordinate point or a bounding box between WGS84 (`EPSG:4326`) and Finland's national projected system ETRS-TM35FIN (`EPSG:3067`). Offline, deterministic, and does not require an NLS API key. Provide either `point` or `bbox` (not both).

**Input Schema (`TransformCoordinatesInput`):**
```python
class TransformPointInput(BaseModel):
    x: float = Field(..., description="Longitude (EPSG:4326) or Easting in meters (EPSG:3067).")
    y: float = Field(..., description="Latitude (EPSG:4326) or Northing in meters (EPSG:3067).")


class TransformCoordinatesInput(BaseModel):
    source_crs: SupportedCRS = Field(..., description="Input CRS: 'EPSG:4326' or 'EPSG:3067'.")
    target_crs: SupportedCRS = Field(..., description="Output CRS: 'EPSG:4326' or 'EPSG:3067'.")
    point: TransformPointInput | None = Field(
        default=None,
        description="Single point to transform. Mutually exclusive with 'bbox'.",
    )
    bbox: BBoxInput | None = Field(
        default=None,
        description="Bounding box to transform (its 'crs' field is ignored in favor of 'source_crs'). Mutually exclusive with 'point'.",
    )
```
*Validation rules:*
- Exactly one of `point` or `bbox` must be provided.
- If `bbox` is provided, `min_x < max_x` and `min_y < max_y`.
- When transforming a bounding box between geographic and projected CRS, `pyproj.Transformer.transform_bounds(..., densify_pts=21)` is used so curved meridians/parallels are accurately enclosed.
- Rounding: WGS84 values rounded to 6 decimal places (~0.11 m precision); ETRS-TM35FIN values rounded to 3 decimal places (1 mm precision).

**Output Schema (`TransformCoordinatesOutput`):**
```python
class TransformedBBox(BaseModel):
    min_x: float
    min_y: float
    max_x: float
    max_y: float


class TransformCoordinatesOutput(BaseModel):
    source_crs: SupportedCRS
    target_crs: SupportedCRS
    point: TransformPointInput | None = None
    bbox: TransformedBBox | None = None
    within_finland_bounds: bool = Field(
        ..., description="True if the input falls inside the Finland spatial envelope."
    )
    warnings: list[str] = Field(
        default_factory=list,
        description="Non-fatal warnings (e.g., coordinates outside Finland envelope, or identical source/target CRS).",
    )
```

---

### Tool 2: `geocode_place_fi`

**Docstring (exposed to LLM):**
> Search Finnish place names, street addresses, or cadastral identifiers using the National Land Survey of Finland (NLS) Geocoding API v2. Returns ranked candidates with both WGS84 (`EPSG:4326`) and ETRS-TM35FIN (`EPSG:3067`) coordinates, municipality, source layer, match confidence, and an ambiguity flag. Use `region` as textual context, `bbox` to strictly restrict an area, or `near` to prioritize nearby candidates.

**Upstream NLS Endpoint:**
- `GET {NLS_BASE_URL}/geocoding/v2/pelias/search`
- Query parameters:
  - `text`: search query string, with optional `region` context appended
  - `size`: capped `1..25` (default `5`)
  - `lang`: `"fi"` | `"sv"` | `"en"` (default `"fi"`)
  - `sources`: comma-joined optional filter (`geographic-names`, `addresses`, `interpolated-road-addresses`, `cadastral-units`, `mapsheets-tm35`)
  - `boundary.rect.min_lon`, `boundary.rect.min_lat`, `boundary.rect.max_lon`, `boundary.rect.max_lat`: optional strict WGS84 search bounds from `bbox`
  - `focus.point.lon`, `focus.point.lat`: optional WGS84 ranking hint from `near`
  - `crs`: `http://www.opengis.net/def/crs/OGC/1.3/CRS84` (WGS84 lon/lat; local `pyproj` derives `EPSG:3067` so both CRS are always returned without extra HTTP calls)
- Auth: HTTP Basic Auth with `username=NLS_API_KEY`, `password=""`.

**Input Schema (`GeocodePlaceInput`):**
```python
GeocodeSource = Literal[
    "geographic-names",
    "addresses",
    "interpolated-road-addresses",
    "cadastral-units",
    "mapsheets-tm35",
]
SupportedLang = Literal["fi", "sv", "en"]


class GeocodePlaceInput(BaseModel):
    query: str = Field(
        ...,
        min_length=2,
        max_length=200,
        description="Finnish place name, street address, or cadastral ID (e.g. 'Joensuu', 'Mannerheimintie 1, Helsinki').",
    )
    sources: list[GeocodeSource] | None = Field(
        default=None,
        description="Optional NLS data sources to restrict search. Defaults to all NLS geocoding sources.",
    )
    region: str | None = Field(
        default=None,
        max_length=100,
        description="Optional region/admin context appended to the query; not a strict filter.",
    )
    bbox: BBoxInput | None = Field(
        default=None,
        description="Optional strict search bounds within Finland (EPSG:4326 or EPSG:3067).",
    )
    near: WGS84Point | None = Field(
        default=None,
        description="Optional approximate WGS84 location to prioritize; does not exclude farther matches.",
    )
    lang: SupportedLang = Field(
        default="fi",
        description="Preferred language for place labels ('fi', 'sv', or 'en').",
    )
    limit: int = Field(
        default=5,
        ge=1,
        le=25,
        description="Maximum number of results to return (1–25, default 5).",
    )
```

**Output Schema (`GeocodePlaceOutput`):**
```python
class GeocodeMatch(BaseModel):
    label: str = Field(..., description="Human-readable formatted label from NLS.")
    name: str = Field(..., description="Primary place or street name.")
    municipality: str | None = Field(default=None, description="Municipality identifier or name as provided by NLS.")
    region: str | None = Field(default=None, description="Region identifier or name as provided by NLS.")
    source: str = Field(..., description="NLS source dataset (e.g. 'addresses', 'geographic-names').")
    layer: str | None = Field(default=None, description="Pelias layer/feature type.")
    confidence: float | None = Field(default=None, description="Match confidence score (0.0–1.0) if provided.")
    coordinates: DualCoordinate


class GeocodePlaceOutput(BaseModel):
    query: str
    count: int
    results: list[GeocodeMatch]
    ambiguous: bool = Field(
        ...,
        description="True when multiple exact-name results resolve to different locations.",
    )
    attribution: str = Field(
        default="Contains data from the National Land Survey of Finland (Maanmittauslaitos), CC BY 4.0."
    )
```

---

### Tool 3: `reverse_geocode_fi`

**Docstring (exposed to LLM):**
> Look up the nearest Finnish address or named place for a given coordinate pair using the NLS Geocoding API v2. Accepts either WGS84 (`EPSG:4326`, `x=lon, y=lat`) or ETRS-TM35FIN (`EPSG:3067`, `x=easting, y=northing`) coordinates within Finland.

**Upstream NLS Endpoint:**
- `GET {NLS_BASE_URL}/geocoding/v2/pelias/reverse`
- If input `crs == "EPSG:3067"`, coordinates are first converted locally via `crs.py` to WGS84 (`point.lon`, `point.lat`).
- Input coordinates are validated against the Finland envelope before making any network request.
- Query parameters:
  - `point.lat`, `point.lon`
  - `size`: capped `1..10` (default `3`)
  - `lang`: `"fi"` | `"sv"` | `"en"` (default `"fi"`)
  - `sources`: optional comma-joined filter
  - `boundary.circle.radius`: optional search radius in kilometers (`0.05..20.0`, default `1.0`)

**Input Schema (`ReverseGeocodeInput`):**
```python
class ReverseGeocodeInput(BaseModel):
    x: float = Field(..., description="Longitude (EPSG:4326) or Easting in meters (EPSG:3067).")
    y: float = Field(..., description="Latitude (EPSG:4326) or Northing in meters (EPSG:3067).")
    crs: SupportedCRS = Field(default="EPSG:4326", description="CRS of input coordinates.")
    radius_km: float = Field(
        default=1.0,
        ge=0.05,
        le=20.0,
        description="Search radius in kilometers (0.05–20.0, default 1.0).",
    )
    sources: list[GeocodeSource] | None = Field(
        default=None,
        description="Optional NLS sources to search (e.g. ['addresses', 'geographic-names']).",
    )
    lang: SupportedLang = Field(default="fi", description="Preferred label language ('fi', 'sv', 'en').")
    limit: int = Field(default=3, ge=1, le=10, description="Maximum number of nearest results (1–10, default 3).")
```

**Output Schema (`ReverseGeocodeOutput`):**
```python
class ReverseGeocodeMatch(GeocodeMatch):
    distance_m: float | None = Field(
        default=None,
        description="Distance from query point to matched feature in meters, if returned by NLS.",
    )


class ReverseGeocodeOutput(BaseModel):
    query_coordinates: DualCoordinate
    count: int
    results: list[ReverseGeocodeMatch]
    attribution: str = Field(
        default="Contains data from the National Land Survey of Finland (Maanmittauslaitos), CC BY 4.0."
    )
```

---

### Tool 4: `query_geographic_names_fi`

**Docstring (exposed to LLM):**
> Query the National Land Survey of Finland (NLS) Geographic Names Register (`Nimistörekisteri`, ~800,000 named places) via OGC API – Features v1. Filter by exact/spelling place name, bounding box (WGS84 or ETRS-TM35FIN), and/or NLS place type code. Returns concise, agent-friendly summaries capped to prevent context-window bloat.

**Upstream NLS Endpoint:**
- `GET {NLS_BASE_URL}/geographic-names/features/v1/collections/places/items`
- Query parameters:
  - `f=json` (GeoJSON output)
  - `limit`: capped `1..25` (default `10`)
  - `name.spelling`: mapped from `name` (when provided)
  - `bbox`: `min_lon,min_lat,max_lon,max_lat` in WGS84 (if input `bbox.crs == "EPSG:3067"`, transformed locally via `crs.py` first; validated against Finland envelope)
  - `placeType`: mapped from `place_type` (optional NLS numeric/URI place-type code, e.g. `3020110` for lake / järvi)

**Input Schema (`QueryGeographicNamesInput`):**
```python
class QueryGeographicNamesInput(BaseModel):
    name: str | None = Field(
        default=None,
        min_length=1,
        max_length=150,
        description="Place name spelling to filter by (e.g. 'Pielinen', 'Koli', 'Saimaa').",
    )
    bbox: BBoxInput | None = Field(
        default=None,
        description="Optional spatial bounding box (EPSG:4326 or EPSG:3067) within Finland.",
    )
    place_type: str | None = Field(
        default=None,
        description="Optional NLS placeType code (e.g. '3020110' for lake/järvi, '4020110' for town/city).",
    )
    limit: int = Field(
        default=10,
        ge=1,
        le=25,
        description="Maximum number of features to return (1–25, default 10).",
    )
    include_geojson: bool = Field(
        default=False,
        description="If True, also include a compact GeoJSON FeatureCollection with minimal properties.",
    )
```
*Validation rules:*
- At least one of `name`, `bbox`, or `place_type` must be provided (prevents unbounded full-table scans of 800k features).
- If `bbox` is provided, `min_x < max_x`, `min_y < max_y`, and it must intersect/fall within the Finland envelope.

**Output Schema (`QueryGeographicNamesOutput`):**
```python
class PlaceNameVariant(BaseModel):
    spelling: str
    language: str | None = Field(default=None, description="ISO 639-3 / NLS language code (e.g. 'fin', 'swe', 'sme').")


class GeographicNameFeature(BaseModel):
    place_id: str = Field(..., description="NLS persistent place identifier.")
    names: list[PlaceNameVariant] = Field(..., description="Official spellings across languages (FI, SV, Saami).")
    place_type: str | None = Field(default=None, description="NLS placeType classification.")
    place_type_group: str | None = Field(default=None, description="NLS placeTypeGroup classification.")
    municipality: str | None = Field(default=None, description="Municipality code or name.")
    elevation_m: float | None = Field(default=None, description="Elevation above sea level in meters, if present.")
    coordinates: DualCoordinate


class QueryGeographicNamesOutput(BaseModel):
    count: int = Field(..., description="Number of features returned in this response.")
    truncated: bool = Field(
        ..., description="True if upstream indicated additional matching features beyond 'limit'."
    )
    features: list[GeographicNameFeature]
    geojson: dict | None = Field(
        default=None,
        description="Compact GeoJSON FeatureCollection, populated only when include_geojson=True.",
    )
    attribution: str = Field(
        default="Contains data from the National Land Survey of Finland (Maanmittauslaitos) Geographic Names Register, CC BY 4.0."
    )
```

---

### Tool 5: `query_forest_stands_fi`

Queries the Metsäkeskus `v1:stand` WFS layer using a required Finland bounding box in `EPSG:4326` or `EPSG:3067`. WGS84 bounds are transformed locally to `EPSG:3067` before the request. `limit` is capped at 25 (default 10); output contains `count`, `truncated`, concise stand summaries, and CC BY 4.0 attribution.

### Tool 6: `query_protected_areas_fi`

Queries SYKE's INSPIRE Protected Sites WFS for Natura 2000 SAC/SPA/SCI, wilderness areas, and state/private nature reserves. Each layer is queried separately with the requested Finland bounding box in `EPSG:3067`; WGS84 bounds are transformed locally. `limit` is capped at 25 (default 10); output contains `count`, `truncated`, normalized site summaries, and CC BY 4.0 attribution.

### Tool 7: `get_crs_reference_fi` (resource fallback)

Takes no arguments and returns the same JSON object as the `fi-geo://crs/reference` resource. Offline, read-only, no API key. Exists for clients that cannot read MCP resources.

### Tool 8: `get_data_sources_fi` (resource fallback)

Takes no arguments and returns the same JSON object as the `fi-geo://sources` resource, including every source's license and attribution. Offline, read-only, no API key. Exists for clients that cannot read MCP resources.

### Tool 9: `query_harvest_notices_fi`

Queries the Metsäkeskus forest-use declaration WFS (`v1:forestusedeclaration`, metsänkäyttöilmoitukset) within a required Finland bbox (`EPSG:4326` or `EPSG:3067`, transformed locally to `EPSG:3067`), sorted newest first by `DECLARATIONARRIVALDATE`. `current_only=true` (default) adds the server-side CQL filter `VALID_NOW=1`. `limit` is capped at 25 (default 10). Output: `count`, `truncated`, notices (`notice_id`, `arrival_date`, `in_force`, `area_ha`, `cutting_purpose_code`, `cutting_method_code`, `stand_number`, dual-CRS `centroid`), and CC BY 4.0 attribution. Codes are returned as published (Metsäkeskus metsätietostandardi code lists); no API key.

### Tool 10: `query_key_habitats_fi`

Queries the Metsäkeskus habitat WFS (`v1:habitat`, valuable forest habitats / erityisen tärkeät elinympäristöt) within a required Finland bbox, transformed locally to `EPSG:3067`. `limit` is capped at 25 (default 10). Output: `count`, `truncated`, habitats (`habitat_id`, `habitat_type_code`, `habitat_subtype_code`, `cutting_restriction_code`, `area_ha`, `main_tree_species`, `measurement_date`, dual-CRS `centroid`), and CC BY 4.0 attribution. Codes are returned as published (Metsäkeskus metsätietostandardi); no API key.

### Tool 11: `query_heritage_sites_fi`

Queries the Finnish Heritage Agency (Museovirasto) protected-sites WFS (`rajapinta_suojellut`) within a required Finland bbox, transformed locally to `EPSG:3067`. Area, point, and line layers for the requested `categories` (default all: `ancient_monument`, `other_heritage_site`, `built_heritage_rky`, `protected_building`, `world_heritage`) are queried concurrently and merged; `limit` caps the merged result at 25 (default 10). The server's bbox filter is unreliable (it returns features kilometres away, depending on `count`), so each layer fetches up to 200 candidates and keeps only features whose geometry intersects the bbox. A layer that answers HTTP 400 (invalid polygons in the source database when `count` and `bbox` are combined) is retried without `count`; a layer that still fails is skipped and named in `warnings`, and the tool fails only if every layer fails. Accepts `around` instead of `bbox` (§1.2). Output: `count`, `truncated`, sites (`site_id`, `name`, `category`, `site_type`, `dating`, `municipality`, `register_url`, `geometry_kind`, dual-CRS `centroid`), and CC BY 4.0 attribution. No API key.

### Tool 12: `get_ground_conditions_fi`

Takes a point (`x`, `y`, `crs`; must be in Finland), `days` (1-14, default 7) and `include_forecast` (default true). Queries FMI open data WFS stored queries: `fmi::observations::weather::daily::simple` (`snow,tday,tmin,tmax,rrday`) for stations within ~0.3°×0.6° of the point, widened once to ~1°×2° if empty, and picks the nearest station by great-circle distance; and `fmi::forecast::harmonie::surface::point::simple` (`temperature,precipitation1h,windspeedms`, 6-hour steps, 48 hours). FMI's `-1` values (no snow cover for `snow`, no precipitation for `rrday`) are reported as `0`. Output: `query_coordinates`, `station` (location, `distance_km`) or null, `latest_snow_depth_cm`, `daily_observations`, `forecast`, `notes`, and CC BY 4.0 attribution. FMI returns XML (BsWfs); documents containing a DTD are rejected and the 8 MiB body cap applies. Deviation from TASKS 6.4: FMI open data exposes no soil-frost observations (`fmi::observations::soil::*` returns no features), so frost is not reported; `notes` says so. No API key.

### Tool 13: `search_datasets_fi`

Searches dataset metadata in the avoindata.suomi.fi CKAN catalogue (`/data/api/3/action/package_search`, `q=<query>`, `rows=<limit>`). Inputs: `query` (2-200 chars), `lang` (`fi`/`sv`/`en`, default `fi`, used for translated titles/publishers and the catalogue page URL), `limit` (1-25, default 10). Output: `query`, `total_matches`, `count`, datasets (`dataset_id`, `title`, `publisher`, `license`, `formats`, `modified`, `description` truncated to 300 chars, `landing_url`, up to 5 HTTPS `resource_urls`), and attribution stating each dataset's own license applies. Metadata only; never fetches dataset contents or follows resource URLs. No API key.

### Tool 14: `query_soil_fi`

Takes a Finland `bbox`, `scale` (`200k` = 1:200 000 nationwide, default; `20k` = 1:20 000 detailed, not nationwide) and `limit` (1-25, default 10). Accepts `around` instead of `bbox` (§1.2). Queries the ArcGIS REST endpoint of the GTK superficial deposits service (`gtkdata.gtk.fi/arcgis/rest/services/Rajapinnat/GTK_Maapera_WFS/MapServer`, layer 49 `maapera_200k_maalajit` / layer 44 `maapera_20k_maalajit`) in two steps: (1) attributes only (`returnGeometry=false`) with a true `esriSpatialRelIntersects` test against the WGS84 envelope; (2) simplified GeoJSON geometry (`maxAllowableOffset=0.0001`) by `objectIds`, only for polygons up to 25 km², to compute centroids. The service's WFS facade was dropped because its bbox filter matches on envelopes (returning polygons that do not touch the area) and sent the whole Gulf of Finland water polygon (~10 MB) for central Helsinki. No server-side paging: `resultRecordCount` fails intermittently on the 1:20 000 layer, so rows are cut to `limit` locally. Each polygon: `polygon_id`, `surface_soil` / `base_soil` (pinta-/pohjamaalaji, trailing ` RT` removed), `surface_soil_class` / `base_soil_class` from the GTK code prefix (1951 bedrock, 1952 till, 1953 coarse-grained, 1954 fine-grained, 1955 organic, 195603 water, 195602 unmapped (Kartoittamaton, often built-up land), else other), `is_peat` (organic), `landform` (20k only), `polygon_area_ha` (whole polygon, may extend beyond the bbox), dual-CRS centroid (null for polygons over 25 km²). Output adds `scale`, `count`, `truncated`, `peat_present`, `class_counts`, and CC BY 4.0 attribution. No API key.

### Tool 15: `query_groundwater_flood_fi`

Takes a Finland `bbox`, `include` (`groundwater`, `flood`; default both) and `limit` (1-25, default 10, groundwater areas). Queries SYKE GeoServer WFS in EPSG:3067, all layers concurrently:
- Groundwater: `inspire_ge:GE.Groundwaterbody` → `groundwater_areas` (`area_code`, `name`, `subtype` Pohjavesialue/Muodostumisalue, `area_class` and description, `municipality`, `quantitative_status`, `chemical_status`, `at_risk`, `recharge_m3_per_day`, `area_km2`, dual-CRS centroid) and `groundwater_truncated`.
- Flood: `inspire_nz:NZ.Tulvavaarakartoitetut_alueet_{Vesistotulva,Meritulva}` → `flood_mapped` (`river`/`sea` → map name; absent = not mapped, which is not "no risk"); `inspire_nz:NZ.Tulvavaaravyohykkeet_{Vesistotulva,Meritulva}_1_{20,100,1000}a` → `flood_zones` (`flood_type`, `return_period_years`, `intersects`, `depth_classes`, `protected_by_structures`). Per zone layer two attribute-only queries with `CQL_FILTER` on `syvsuojluokka_id` (0 dry land, 1-11 water depths, 12 behind permanent defences, 99 permanent water): depths `BETWEEN 1 AND 11` sorted `syvsuojluokka_id D` (up to 25 polygons, so the deepest class is always included; listed deepest first), and `= 12` with `count=1` for the protection flag; `inspire_nz:NZ.Merkittavat_tulvariskialueet` → `flood_risk_areas` (`name`, `significance`, `flood_types`). Flood layers request only attribute columns (`propertyName`), never geometry.

A failed layer is listed in `warnings` (`<layer>: <code> - <message>`) and the other results are still returned; only if every layer fails does the tool return that error. CC BY 4.0 attribution. No API key.

### Tool 16: `get_site_constraints_fi`

Takes a Finland `bbox`, `buffer_m` (0-2000, default 0; widens the TM35FIN bbox on every side) and `limit` (1-10, default 5, per layer). Runs seven queries concurrently, reusing the single-layer clients: SYKE protected areas (as `query_protected_areas_fi`), Metsäkeskus key habitats (as `query_key_habitats_fi`), Museovirasto heritage (as `query_heritage_sites_fi`), SYKE groundwater areas and 1/100-year river and sea flood zones (as `query_groundwater_flood_fi`), and SYKE watercourses (`inspire_hy:HY.Network.WatercourseLink`, attributes only: `watercourse_id`, `length_m`, `wider_than_5m_length_m`, `main_basin_no`). Output: `searched_bbox_tm35fin`, `buffer_m`, `flags` (`protected_area`, `key_habitat`, `heritage_site`, `groundwater_area`, `flood_zone_1_100a`, `watercourse`: true/false, or null when the layer failed), the per-layer item lists, `truncated` (layers with more items), `warnings` (`<layer>: <code> - <message>`), and `attributions` (SYKE, Metsäkeskus, Museovirasto; CC BY 4.0). Fails only if every layer fails. Deviation from TASKS 6.6: "water bodies" uses the SYKE watercourse network (streams/rivers), because the NLS topographic lakes need an API key; the buffer widens the bbox rather than buffering geometry. Screening aid, not a legal determination.

### Tool 17: `run_geo_operation_fi` (offline)

Inputs: `operation` (`area`, `length`, `distance`, `buffer`, `intersection`), `geometry` and optional `geometry_b` (GeoJSON `Point`, `MultiPoint`, `LineString`, `MultiLineString`, `Polygon`, `MultiPolygon`), `crs` (`EPSG:4326` default or `EPSG:3067`), `buffer_m` (0-5000, required for `buffer`). `distance` and `intersection` require `geometry_b`. Geometries are transformed to EPSG:3067 and measured planar with shapely 2.x; invalid polygons are repaired with `make_valid` and noted. Output: `operation`, `crs`, `area_m2`/`area_ha` (area, buffer, intersection), `length_m`, `distance_m`, `intersects`, `result_geometry` (buffer/intersection, back in `crs`, rounded to 7 decimals for EPSG:4326 or 3 for EPSG:3067), `notes`. Caps: 5000 input vertices in total, finite coordinates within Finland. Never evaluates expressions or code and never calls the network (`openWorldHint=false`). Deviation from TASKS 6.7: the operation is named `intersection`.

### Tool 18: `render_map_fi` (offline)

Inputs: `features` (1-500 GeoJSON Features, `geometry` of the Tool 17 types, optional `properties`; at most 20000 vertices in total, all in Finland), `crs` (input, default `EPSG:4326`), `title` (≤120 chars), `label_property` (default `name`), `attributions` (≤6 strings printed on the map; pass each source tool's `attribution`), `width` (200-1600 px, default 800). Draws in ETRS-TM35FIN: polygons, lines and points in a six-colour cycle, labels at representative points, scale bar, north arrow, attribution lines. Minimum extent 500 m, 5 % padding, height capped at 1600 px. Output: `mime_type` `image/svg+xml`, `svg` (standalone document; all text XML-escaped), `width`, `height`, `feature_count`, `bbox_tm35fin`, `notes` (warns when no attributions were given). Output capped at 2 MiB.

### Tool 19: `export_fi` (offline)

Inputs: `features` (as Tool 18), `crs`, `format` (`geojson` default or `csv`), `output_crs` (`EPSG:4326` default or `EPSG:3067`), `filename` (stem, `^[A-Za-z0-9._-]{1,64}$`). GeoJSON: RFC 7946 FeatureCollection with the input properties (a note is added if `output_crs` is EPSG:3067). CSV: one column per property key in first-seen order (max 50), non-string values JSON-encoded, cells starting with `= + - @` or tab/CR prefixed with `'` against spreadsheet formula injection, plus `geometry_wkt` (7 decimals in EPSG:4326, 3 in EPSG:3067). Output: `format`, `mime_type`, `filename` (`<stem>.geojson|csv`), `output_crs`, `feature_count`, `content`, `notes`. Output capped at 2 MiB.

Deviations from TASKS 6.14: the map is SVG (no raster or tile dependency), not PNG; export is GeoJSON or CSV, not GeoPackage, because a binary file over MCP would need base64 resources; interactive maps wait for MCP Apps (task 5.1).

### Tool 20: `get_vegetation_index_fi`

Inputs: `area` (GeoJSON `Polygon`/`MultiPolygon` in Finland, ≤ 25 km², ≤ 1000 vertices, valid), `crs` (default `EPSG:4326`), `start_date`, `end_date` (≤ 366 days inclusive; end clipped to today), `interval_days` (5-31, default 10), `max_cloud_coverage` (0-100 %, default 40, scene-level filter). Credentials: the caller's Copernicus Data Space OAuth client in `X-Copernicus-Client-Id` and `X-Copernicus-Client-Secret` (stdio: `COPERNICUS_CLIENT_ID` / `COPERNICUS_CLIENT_SECRET` env); missing → `MISSING_API_KEY` before any request; rejected → `UPSTREAM_AUTH_ERROR`. Flow: client-credentials token from `identity.dataspace.copernicus.eu` (per call, not cached), then `POST sh.dataspace.copernicus.eu/api/v1/statistics` with the area in EPSG:3067, `sentinel-2-l2a`, 10 m resolution, `aggregationInterval P<n>D`, and an evalscript computing NDVI = (B08-B04)/(B08+B04) with SCL 3 and 8-11 (shadow, cloud, cirrus, snow) masked. Output: `area_km2`, `start_date`, `end_date`, `intervals` (`start`, `end`, `mean`, `min`, `max`, `std_dev`, `valid_fraction`; only intervals with a cloud-free pixel), `skipped_intervals`, `notes`, Copernicus attribution. Quota: each call costs Sentinel Hub processing units from the caller's own account. Tested with mocks only (no live call in CI or during development).

### Tool 21: `get_forest_inventory_fi`

Inputs: `x`, `y`, `crs` (default `EPSG:4326`; point must be in Finland), `window_pixels` (1, 3, 5, 7 or 9; default 3 = 48 m square of 16 m pixels centred on the point). No API key. Source: Luke Multi-source National Forest Inventory 2023 GeoTIFFs, read with HTTP Range requests (see `docs/ARCHITECTURE.md` §8). Output: `query_coordinates` (dual CRS), `reference_year` (2023), `pixel_size_m` (16), `window_pixels`, `window_size_m`, `status` (`forestry_land`, `outside_forestry_land` for fields, built-up land, water or outside Finland, `no_satellite_cover`), `valid_pixels`, the class estimates `land_class`, `fra_class`, `site_main_class`, `site_fertility_class` (each `code`, English `label`, `share` of valid pixels; most common class in the window; fertility labels follow the mineral-soil or mire scale), `stand` (`age_years`, `mean_height_m`, `mean_diameter_cm`, `basal_area_m2_ha`, `canopy_cover_pct`), `volume_m3_ha` (`total`, `pine`, `spruce`, `birch`, `other_broadleaved`), `dominant_species` (largest volume), `notes` (per-pixel error warning) and the Luke attribution. Continuous values are means over valid pixels; codes 32766 and 32767 are excluded. Upstream failures map to the usual `UPSTREAM_*` errors; an unexpected file layout gives `UPSTREAM_PARSE_ERROR`.

### Tool 22: `lookup_property_fi`

Requires the caller's NLS API key (`X-NLS-API-Key` over HTTP, `NLS_API_KEY` in stdio), sent as HTTP Basic auth; missing → `MISSING_API_KEY`. Inputs: either `property_id` (hyphenated `49-452-2-1321`, parts zero-padded to 3-3-4-4, or 14 digits; otherwise `INVALID_INPUT`) or a point `x`, `y` with `crs` (default `EPSG:4326`, must be in Finland); `include_geometry` (default false); `limit` (1-50 parcels, default 20). Source: `kiinteisto-avoin/simple-features/v3/collections/PalstanSijaintitiedot/items` in EPSG:3067. By ID: `kiinteistotunnus=<14 digits>`. By point: parcels in a ±1 m bbox, the one covering the point gives the property ID, then all its parcels are fetched. Output: `found`, `property_id`, `property_id_display`, `municipality_code`, `query_coordinates`, `parcel_count`, `total_area_ha`, `truncated`, `parcels` (`area_ha` planar in EPSG:3067, `centroid` dual CRS, `contains_query_point`, optional WGS84 `geometry`), `register_date` (`meta.rekisteritilannepvm`), `notes`, NLS cadastral attribution. No owner, valuation or building data (not in the open service).

### Tool 23: `get_terrain_fi`

Requires the caller's NLS API key, as Tool 22. Inputs: a point (`x`, `y`, `crs`) or a `bbox` (each side ≤ 10 km, else `INVALID_INPUT` before any request). Source: WCS 2.0.1 `GetCoverage` on `ortokuvat-ja-korkeusmallit/wcs/v2`, `coverageId=korkeusmalli_2m`, `format=text/plain` (ESRI ASCII grid, nil `-9999`), `subset=E(..)`, `subset=N(..)` in EPSG:3067, snapped to the cell grid. Point: a 40 m window at 2 m; `elevation_m` (bilinear), `slope_deg` and `aspect_deg` from a least-squares plane over the window (`aspect_direction` N…NW or `flat` below 1°), `local_min_m`, `local_max_m`. Area: cell size is the smallest of 2, 4, 8, 16, 32 or 64 m giving ≤ 200 cells a side (`scaleFactor` 1/2ⁿ; other factors return duplicated values); output `resolution_m`, `cell_count`, `valid_fraction`, elevation min/mean/max, `relief_m`, `lowest_point`/`highest_point` (dual CRS), slope mean/p90/max (Horn's method), `slope_classes` (flat < 2°, gentle 2-5, moderate 5-15, steep 15-30, very_steep ≥ 30), `aspect_shares` (8 directions, cells ≥ 2°). Heights are N2000. Output: `mode` (`point`/`area`), `point` or `area`, `notes`, NLS elevation attribution. No raw raster is returned.

---

## 3. MCP Resources (Read-Only)

### Resource 1: `fi-geo://crs/reference`
- **MIME Type:** `application/json`
- **Purpose:** Static, offline reference for AI agents working with Finnish spatial data.
- **Contents:**
  - `EPSG:3067` (ETRS-TM35FIN): axis order (`Easting, Northing`), units (meters), valid Finland bounds, usage notes (standard for NLS, Metsäkeskus, SYKE).
  - `EPSG:4326` / `OGC:CRS84` (WGS84): axis order nuances (`lon, lat` in GeoJSON vs `lat, lon` in ISO/EPSG), valid Finland bounds.
  - Mention of `EPSG:3873`–`EPSG:3885` (ETRS-GK19..31FIN municipal zones) for awareness in future versions.

### Resource 2: `fi-geo://sources`
- **MIME Type:** `application/json`
- **Purpose:** Machine-readable catalog of supported data sources, API versions, base URLs, authentication requirements, and license/attribution requirements.
- **Contents:**
  - `nls_geocoding_v2`: `https://avoin-paikkatieto.maanmittauslaitos.fi/geocoding/v2/pelias/`, requires `NLS_API_KEY`, license `CC BY 4.0`.
  - `nls_geographic_names_v1`: `https://avoin-paikkatieto.maanmittauslaitos.fi/geographic-names/features/v1/`, requires `NLS_API_KEY`, license `CC BY 4.0`.
  - `metsakeskus_forest_stands_wfs`: `https://avoin.metsakeskus.fi/rajapinnat/v1/stand/ows`, no API key required, license `CC BY 4.0`.
  - `syke_protected_sites_wfs`: `https://paikkatiedot.ymparisto.fi/geoserver/inspire_ps/wfs`, no API key required, license `CC BY 4.0`.

---

## 4. MCP Prompts

Prompts are plain-text task recipes (`src/fi_geo_mcp/prompts.py`) that clients show as slash commands. Each names only real tools, tells the agent to carry on when a key is missing, and ends with a sources list built from the tools' attribution strings. Radii are clamped to the 1-5000 m range of `around` (§1.2).

| Prompt | Arguments | Tools it chains |
| --- | --- | --- |
| `site_spatial_brief_fi` | `location`, `radius_km` (1.0) | geocode/reverse geocode, `get_site_constraints_fi`, `query_soil_fi`, forest stands and inventory, terrain, property, place names |
| `plot_screening_fi` | `location`, `radius_m` (300) | `get_site_constraints_fi`, `query_soil_fi`, `get_terrain_fi`, `lookup_property_fi` |
| `forest_check_fi` | `location`, `radius_m` (500) | `query_forest_stands_fi`, `get_forest_inventory_fi`, `query_key_habitats_fi`, `query_harvest_notices_fi`, `query_protected_areas_fi` |
| `flood_soil_check_fi` | `location`, `radius_m` (300) | `query_groundwater_flood_fi`, `query_soil_fi`, `get_terrain_fi`, `get_ground_conditions_fi` |
| `property_map_fi` | `property_id` | `lookup_property_fi`, `get_site_constraints_fi`, `query_soil_fi`, `render_map_fi`, `export_fi` |

`location` may be a place name (geocoded with the caller's NLS key) or coordinates; without a key the prompt tells the agent to ask the user for coordinates rather than guess.
