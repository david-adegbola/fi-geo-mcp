# Testing Strategy — `fi-geo-mcp`

All tests run strictly inside Docker via `make test`, `make test-integration`, and `make lint`. Zero Python or test binaries are executed on the host machine.

---

## 1. Test Pyramid & Philosophy

1. **Offline Unit Tests (`test_crs.py`, `test_geometry.py`, `test_resources.py`)** — Fast, deterministic, zero network, zero API key required. Verify projection math, Finland bounds, geometry summaries, and static MCP resources.
2. **Mocked HTTP & Tool Contract Tests** — Use `pytest-asyncio` and `respx` to mock NLS, Metsäkeskus, and SYKE HTTP requests. Verify provider parsing, tool contracts, edge cases, error mapping, response capping, and secret redaction.
3. **Optional Live Integration Tests (`test_integration_nls.py`)** — Marked with `@pytest.mark.integration`. Excluded from default `make test` and CI; executed on demand via `make test-integration` when a valid `NLS_API_KEY` is present in `.env` or `.env.local`.

---

## 2. CRS Unit Tests (`tests/test_crs.py`)

### 2.1 Reference Finnish Cities (WGS84 `EPSG:4326` <-> ETRS-TM35FIN `EPSG:3067`)

Verify forward (`EPSG:4326 -> EPSG:3067`), inverse (`EPSG:3067 -> EPSG:4326`), and round-trip accuracy across Finland (south, west, east, north):

| City | WGS84 `(lon, lat)` | Expected ETRS-TM35FIN `(easting, northing)` | Tolerance |
| :--- | :--- | :--- | :--- |
| **Helsinki** (Senate Square) | `(24.952548, 60.169520)` | `(386_394.843, 6_672_051.648)` | Reference transform ±0.01 m |
| **Joensuu** (Market Square) | `(29.763600, 62.601000)` | `(641_858.777, 6_944_173.334)` | Reference transform ±0.01 m |
| **Turku** (Cathedral) | `(22.278300, 60.452400)` | `(240_389.684, 6_711_109.468)` | Reference transform ±0.01 m |
| **Vaasa** (City Center) | `(21.616500, 63.095100)` | `(228_435.819, 7_007_573.986)` | Reference transform ±0.01 m |
| **Rovaniemi** (Arctic Circle) | `(25.729400, 66.503900)` | `(443_475.103, 7_376_652.829)` | Reference transform ±0.01 m |

*Note:* These 3-decimal `EPSG:3067` reference values are computed with `pyproj` inside Docker using `always_xy=True` and asserted to ±0.01 m. The tests also check inverse/forward round trips using the output precision of each CRS.

### 2.2 Bounding-Box & Validation Edge Cases

- **BBox Densification:** Transforming a Finland-wide WGS84 bbox `(19.5, 59.5, 31.5, 70.1)` to `EPSG:3067` and back must strictly enclose the original corners (`densify_pts=21`).
- **Same-CRS Identity:** `EPSG:3067 -> EPSG:3067` returns identical coordinates and adds a non-fatal warning.
- **Outside Finland Envelope:** Valid global point (e.g., Stockholm `(18.0686, 59.3293)` or London `(-0.1276, 51.5072)`) transforms in `transform_coordinates` with `within_finland_bounds=False` and a clear warning.
- **Swapped Axis Detection:** Passing `(60.17, 24.95)` as `(lon, lat)` fails Finland bounds check with a helpful hint that `lon` and `lat` may be swapped.
- **Impossible Coordinates:** `lat=95.0`, `lon=200.0`, `NaN`, `Inf`, or `min_x >= max_x` return structured `INVALID_COORDINATES` / `INVALID_INPUT` errors.
- **Mutually Exclusive Input:** Passing both `point` and `bbox`, or neither, returns `INVALID_INPUT`.

---

## 3. Mocked HTTP & Tool Tests (`respx`)

All HTTP tests use `respx.mock(assert_all_called=True)` so no real network calls ever leave the container during `make test`.

### 3.1 `tests/test_nls_client.py` (Client, Auth & Resilience)

- **Auth Header Verification:** Assert `Authorization: Basic <base64(key:)>` is sent and `api-key` is **not** in the request URL query string.
- **Missing API Key:** Calling any NLS client method when `NLS_API_KEY` is unset raises `MissingApiKeyError` without attempting a network call.
- **HTTP Error Mapping:**
  - `401 Unauthorized` / `403 Forbidden` -> `UPSTREAM_AUTH_ERROR`
  - `429 Too Many Requests` (with `Retry-After: 30`) -> `UPSTREAM_RATE_LIMITED` with `details={"retry_after_seconds": 30}`
  - `429 Too Many Requests` (without `Retry-After`) -> `UPSTREAM_RATE_LIMITED` with `retry_after_seconds=None`
  - `500 Internal Server Error` / `503 Service Unavailable` -> `UPSTREAM_HTTP_ERROR` with `upstream_status`
  - `httpx.ReadTimeout` / `httpx.ConnectTimeout` -> `UPSTREAM_TIMEOUT`
  - Invalid / non-JSON body (`200 OK` with HTML error page) -> `UPSTREAM_PARSE_ERROR`
  - Upstream JSON responses larger than 8 MiB -> `UPSTREAM_RESPONSE_TOO_LARGE`, rejected before JSON parsing.
- **Secret Redaction Test:** Force an `httpx` exception containing a fake key (`super-secret-nls-key-123`) in headers or URL; assert the secret string NEVER appears in the returned `ToolErrorResponse` or captured log records (`caplog`).

### 3.2 `tests/test_tools_geocoding.py`

- **`geocode_place_fi`:**
  - Happy path (`"Joensuu"`): mocks NLS Pelias `/search` GeoJSON fixture; verifies normalized `DualCoordinate` (both `wgs84` and `etrs_tm35fin`), `municipality`, `source`, `confidence`, and CC BY 4.0 `attribution`.
  - Same-name candidates across locations set `ambiguous=True`, including when the output `limit` is one; `region`, `bbox`, and `near` context are forwarded to NLS, and spatial context outside Finland is rejected locally.
  - Filtered `sources=["addresses"]` and `lang="sv"`: verifies exact upstream query params.
  - Empty results (`{"type": "FeatureCollection", "features": []}`): returns `count=0, results=[]` cleanly (not an error).
  - Malformed input (`query=""`, `limit=100`): rejected with `INVALID_INPUT`.
  - Upstream `429` / `500`: returns structured `ToolErrorResponse`.
- **`reverse_geocode_fi`:**
  - Happy path with `EPSG:4326` input (Helsinki): verifies `point.lat` / `point.lon` params and `distance_m` parsing.
  - Happy path with `EPSG:3067` input (Joensuu easting/northing): verifies automatic local conversion to WGS84 before calling NLS `/reverse`.
  - Out-of-Finland coordinates (e.g. Paris `(2.3522, 48.8566)`): rejected locally with `OUT_OF_FINLAND_BOUNDS` before any HTTP request is made.
  - Empty results & upstream `401`/`500` handling.

### 3.3 `tests/test_tools_geographic_names.py`

- **Query by `name`:** Mocks `/collections/places/items` with multi-language `names` (`fin`, `swe`, `sme`), `placeType`, `elevation`, and `Point` geometry; verifies concise summary schema and `DualCoordinate`.
- **Query by `bbox` in `EPSG:3067`:** Verifies local transform to WGS84 `bbox` param sent to NLS OGC API Features.
- **Query by `place_type`:** Verifies `placeType` query parameter forwarding.
- **Result Capping & Truncation:** When upstream returns `links` with `rel="next"` or `numberMatched > limit`, verify `truncated=True` and `len(features) <= limit`.
- **Compact GeoJSON Toggle:** Verify `geojson` is `None` when `include_geojson=False` (default) and a compact `FeatureCollection` when `include_geojson=True`.
- **Missing Filter Guard:** Calling with `name=None, bbox=None, place_type=None` returns `INVALID_INPUT` without making an HTTP request.

### 3.4 `tests/test_resources.py`

- Verify `fi-geo://crs/reference` returns valid JSON containing `EPSG:3067` and `EPSG:4326` entries and works with `NLS_API_KEY` unset.
- Verify `fi-geo://sources` returns valid JSON listing NLS Geocoding v2, NLS Geographic Names v1, and `CC BY 4.0` license metadata.

### 3.5 `tests/test_tools_forestry.py` and `tests/test_tools_environment.py`

- Verify Metsäkeskus WFS property names are normalized when upstream sends uppercase fields and that useful stand summaries are returned.
- Verify SYKE protected-site layers are queried separately, live-style attributes are normalized, and combined results respect the output limit and `truncated` flag.

### 3.6 `tests/test_geometry.py`, `tests/test_transports.py`, and `tests/test_docs_site.py`

- Verify polygon and multipolygon centroids account for area and holes, plus malformed geometries are rejected.
- Verify supported MCP transports, allowed and rejected HTTP hosts/origins, and required static documentation-site contracts.
- `tests/test_tool_schemas.py`: every tool's published `inputSchema` must equal its Pydantic input model's JSON schema (types, bounds such as `limit` caps, defaults, descriptions, required fields).

---

## 4. Live Integration Tests (`tests/test_integration_nls.py`)

Marked with `@pytest.mark.integration` and skipped automatically if `NLS_API_KEY` is unset:

1. `geocode_place_fi(query="Kirkkokatu 1 Helsinki", sources=["interpolated-road-addresses"], limit=3)` -> returns a match in Helsinki.
2. `geocode_place_fi(query="Joensuu", region="Pohjois-Karjala", bbox=..., near=...)` -> resolves the candidate within the Joensuu area rather than same-name places elsewhere.
3. `reverse_geocode_fi(x=386394.843, y=6672051.648, crs="EPSG:3067")` -> returns a Helsinki match.
4. `query_geographic_names_fi(name="Pielinen", limit=5)` -> returns at least 1 feature with `Pielinen` in `names`.

Run manually via:

```bash
make test-integration
```

---

## 5. Quality Gates & CI Verification

Every PR and push runs inside Docker via `.github/workflows/ci.yml`:

1. `docker compose build`
2. `ruff check src tests` (linting & import sorting)
3. `ruff format --check src tests` (formatting)
4. `pytest -m "not integration"` (full unit + `respx` mocked suite)
