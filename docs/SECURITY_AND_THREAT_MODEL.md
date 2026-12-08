# Security & Threat Model — `fi-geo-mcp`

`fi-geo-mcp` is a stateless MCP server that bridges untrusted LLM tool arguments to external Finnish government APIs (`avoin-paikkatieto.maanmittauslaitos.fi`) using a user's personal `NLS_API_KEY`.

---

## 1. Prioritized Threat Table

| ID | Threat | Attack Vector / Failure Mode | Severity | Mitigation (Mandatory) |
| :--- | :--- | :--- | :--- | :--- |
| **T1** | **API Key Leakage** | `NLS_API_KEY` leaked in `httpx` exception strings, URL query logs, `stderr` tracebacks, or MCP tool error responses. | **Critical** | Store key in `pydantic.SecretStr`. Transmit via HTTP Basic Auth header (never URL query param). Attach a regex/token redaction filter to both logging and `errors.py` error serialization. Never return raw stack traces. |
| **T2** | **SSRF / Host Injection** | Malicious prompt tries to redirect upstream requests to internal/metadata IPs or arbitrary domains. | **High** | `NLS_BASE_URL` is configured strictly via environment variable (`config.py`), never from MCP tool arguments. All endpoint paths are hardcoded constants in `clients/nls.py`. |
| **T3** | **Context-Window DoS / Memory Exhaustion** | Agent requests `limit=10000`, an unbounded scan, or a very large upstream response, exhausting container RAM or LLM context. | **High** | Pydantic hard-caps `limit` (`<= 25` for search/places, `<= 10` for reverse). `query_geographic_names_fi` requires at least one filter (`name`, `bbox`, or `place_type`). Upstream JSON is streamed and capped at 8 MiB before parsing. |
| **T4** | **Coordinate Injection / Swapped Axes / NaN** | Agent passes `NaN`, `Inf`, `lat=95`, or swapped `(lat, lon)` causing `pyproj` errors or bogus upstream queries. | **Medium** | Strict Pydantic numeric validation (reject `NaN`/`Inf`, validate `min < max`). Reject out-of-Finland coords locally (`OUT_OF_FINLAND_BOUNDS`) before calling NLS endpoints. |
| **T5** | **Stdout Protocol Corruption (`stdio` mode)** | Stray `print()` or library logs written to `stdout` break JSON-RPC framing in `stdio` MCP clients. | **Medium** | Configure all Python logging strictly to `sys.stderr`. Ban `print()` in `src/` via review and `ruff` checks. |
| **T6** | **Upstream Rate-Limit Amplification** | Tight retry loops on HTTP `429` burn the user's NLS quota and risk key suspension. | **Medium** | Zero automatic retries on `429` or `4xx`. Map `429` immediately to `UPSTREAM_RATE_LIMITED` with `Retry-After` seconds. |
| **T7** | **Container Privilege Escalation** | Running Python process as `root` inside Docker. | **Medium** | `Dockerfile` creates and switches to non-root `appuser` (UID 1000). The base image's pip is upgraded past published advisories; `pip-audit` on the dev image reports no known vulnerabilities. `.env` is excluded from `.dockerignore` and `.gitignore`. |
| **T8** | **PII Leakage in Logs** | User-supplied home addresses or coordinates logged at `INFO` level. | **Low** | Default `INFO` logs record only tool name, status code, and elapsed ms—never raw query text or coordinates. |

---

## 2. Secret & Authentication Rules

1. `NLS_API_KEY` MUST NEVER be committed to Git (`.env` is in `.gitignore` and `.dockerignore`).
2. `clients/nls.py` constructs `httpx.BasicAuth(username=api_key.get_secret_value(), password="")` per client instance.
3. `errors.py` sanitizes any string before placing it in `ToolErrorResponse.message` or `details`, redacting:
   - Exact occurrences of the configured `NLS_API_KEY` value -> `[REDACTED]`
   - Any `api-key=[^&\s]+` pattern -> `api-key=[REDACTED]`
   - Any `Authorization:\s*Basic\s+\S+` pattern -> `Authorization: Basic [REDACTED]`

---

## 3. Input Validation & Defense-in-Depth

- Every MCP tool validates inputs through a strict Pydantic v2 model (`schemas/`).
- `crs.py` independently validates finite floats (`math.isfinite`), global WGS84 bounds (`-180 <= lon <= 180`, `-90 <= lat <= 90`), and Finland envelope checks before any transformation or network call.
- `httpx.AsyncClient` enforces explicit timeouts (`connect=5s`, `read=15s`, `write=5s`, `pool=5s`) and `follow_redirects=False` (preventing redirect-based SSRF or auth-header leakage to third-party hosts).
- Upstream JSON responses are streamed and capped at 8 MiB before parsing to bound per-response memory use.
- FMI XML responses use the same 8 MiB cap and are rejected if they contain a DTD or entity declaration before `xml.etree` parsing.
- `run_geo_operation_fi` accepts only a fixed `operation` enum and plain GeoJSON geometry types (no GeometryCollection, no expressions, no code); coordinates must be finite, lie in Finland, and total at most 5000 vertices across both geometries; `buffer_m` is capped at 5000 m. It never makes network calls.
- `render_map_fi` / `export_fi` are offline, cap input at 500 features / 20000 vertices and output at 2 MiB, XML-escape every SVG text node, restrict export file names to `[A-Za-z0-9._-]`, and prefix CSV cells that start with `= + - @` (or tab/CR) with `'` to block spreadsheet formula injection.
- `get_vegetation_index_fi` reads the caller's Copernicus client ID/secret from `X-Copernicus-Client-Id` / `X-Copernicus-Client-Secret` (stdio: env), exchanges them for a token per call, and never caches, logs or returns the secret or token; error messages are redacted with the secret. Missing credentials fail with `MISSING_API_KEY` before any network call. Area ≤ 25 km², range ≤ 366 days, ≤ 1000 vertices.
- `lookup_property_fi` and `get_terrain_fi` use the caller's NLS key exactly like the other NLS tools (Basic auth, never in URLs, redacted from errors, no shared fallback over HTTP unless `NLS_ALLOW_ENV_KEY_FALLBACK`). Property lookups are one feature at a time with ≤ 50 parcels and no owner data, so the tool cannot be used to bulk-harvest the register. Terrain grids are capped at 200 x 200 cells (≈ 300 KB of text) and bboxes at 10 km a side; only summary statistics are returned.
- `get_forest_inventory_fi` needs no credentials. It only issues HTTP Range requests to the fixed Luke GeoTIFF base URL (no caller-controlled URLs): a 128 KiB header per theme (cached) and at most 4 tiles of ≤ 2 MiB per theme for a ≤ 9 x 9 pixel window. A server that ignores `Range` is rejected (expects 206) and bodies stay under the 8 MiB cap. The pure-Python LZW decoder stops at the last needed pixel, caps its table at 4096 entries, rejects invalid codes, and runs in a worker thread.
- Streamable HTTP enforces a 4 MiB request-body cap and validates `Host` and non-empty `Origin` headers against configured allowlists. Missing `Origin` is allowed for native clients.

---

## 4. Public `streamable-http` Deployment Guidance

The pinned SDK (`mcp>=2.3.0,<3.0.0`) serves MCP `2024-11-05` … `2025-11-25` (with `initialize`) and the stateless `2026-07-28` protocol; `tests/test_transports.py` covers both, and `tests/test_auth.py` re-verifies protected-resource metadata, `WWW-Authenticate` and RFC 8707 resource validation (`validate_token_resource=True`).

- `streamable-http` binds to `127.0.0.1` unless `MCP_HOST` or `--host` says otherwise, so a server started on a laptop is not reachable from the local network. The Docker images set `MCP_HOST=0.0.0.0` so the published port works; the `Host` allowlist does not stop non-browser clients, so expose a non-loopback port only behind authentication.
- `fi-geo-mcp` runs with `stateless_http=True` and `json_response=True` so any container replica can serve requests behind a standard HTTPS load balancer with zero sticky session state.
- Production Streamable HTTP requires `MCP_AUTH_REQUIRED=true`; its Auth0 verifier accepts only RS256 tokens with the configured issuer and API audience, using the Auth0 JWKS endpoint with bounded caching and response size.
- Set `AUTH0_ISSUER_URL`, `AUTH0_AUDIENCE`, and `MCP_RESOURCE_URL` in the deployment environment. The Auth0 API identifier, `AUTH0_AUDIENCE`, and `MCP_RESOURCE_URL` must be the same URL (including `/mcp`), and the Auth0 tenant must map the RFC 8707 `resource` parameter to the audience (Resource Parameter Compatibility Profile, or that API as the tenant Default Audience). Do not copy the Auth0 web application's client secret into the MCP server; JWT verification uses public signing keys.
- The MCP SDK publishes protected-resource metadata and returns `401` for requests without a valid bearer token. Clients must be configured to obtain an Auth0 access token for the API audience; the NLS key remains a separate optional per-request header.
- Continue to place the service behind HTTPS termination and network/IP rate limiting. Never expose an unauthenticated container holding a shared personal `NLS_API_KEY` on the public internet.
