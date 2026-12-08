# Compliance, Licensing & Legal Requirements — `fi-geo-mcp`

Because `fi-geo-mcp` proxies authoritative Finnish public-sector open data, licensing attribution, API terms, and privacy hygiene are non-negotiable requirements baked directly into tool outputs and resources.

---

## 1. Open-Data Licensing & Mandatory Attribution

### 1.1 National Land Survey of Finland (Maanmittauslaitos / NLS)

- **License:** Creative Commons Attribution 4.0 International (**CC BY 4.0**).
- **Mandatory Attribution Rule:** Any output derived from NLS Geocoding API v2, NLS Geographic Names OGC API – Features v1, the open Cadastral Register (`kiinteisto-avoin`) or the 2 m elevation model MUST include clear attribution to the National Land Survey of Finland (Maanmittauslaitos).
- **Implementation Requirement:**
  - Every response from `geocode_place_fi`, `reverse_geocode_fi`, `query_geographic_names_fi`, `lookup_property_fi` and `get_terrain_fi` includes a non-removable `attribution` field naming NLS and CC BY 4.0. Geographic Names, cadastral and elevation output also identify the specific dataset.
  - `lookup_property_fi` uses only the open cadastral service (parcel boundaries and property IDs). It returns no owner, valuation or other personal data, and states that boundaries are not legally binding surveys.
  - The MCP resource `fi-geo://sources` publishes the exact dataset name, provider, license (`CC BY 4.0`), and license URL (`https://creativecommons.org/licenses/by/4.0/`).

### 1.2 Finnish Forest Centre (Metsäkeskus) & SYKE (Active in v1)

- **Finnish Forest Centre (Suomen metsäkeskus):** Open forest stand WFS data under **CC BY 4.0** (attribution included in every `query_forest_stands_fi` response). Open forest-use declaration (harvest notice) WFS data under **CC BY 4.0** (attribution included in every `query_harvest_notices_fi` response). Open valuable-habitat WFS data under **CC BY 4.0** (attribution included in every `query_key_habitats_fi` response).
- **Finnish Environment Institute (SYKE):** Open INSPIRE Protected Sites / Natura 2000 WFS data under **CC BY 4.0** (attribution included in every `query_protected_areas_fi` response). Open INSPIRE groundwater area (`inspire_ge`) and flood hazard (`inspire_nz`) WFS data under **CC BY 4.0** (attribution included in every `query_groundwater_flood_fi` response). `get_site_constraints_fi` combines SYKE, Metsäkeskus and Museovirasto layers and returns all three attributions in `attributions`.

### 1.3 Finnish Heritage Agency (Museovirasto)

- Protected cultural heritage WFS data (ancient monuments, RKY, protected buildings, World Heritage) under **CC BY 4.0**; attribution included in every `query_heritage_sites_fi` response.
- Ancient monument locations are public register data; outputs link to the official register entry rather than reproducing full records.

### 1.4 Finnish Meteorological Institute (FMI)

- Open data WFS observations and forecasts under **CC BY 4.0**; attribution included in every `get_ground_conditions_fi` response.

### 1.5 avoindata.suomi.fi Catalogue

- `search_datasets_fi` returns catalogue metadata only and never downloads dataset contents. Each result carries the dataset's own `license`; agents must apply that license if they later use the data.

### 1.6 Geological Survey of Finland (GTK)

- Superficial deposits (Maaperä) map data under GTK's open licence, compatible with **CC BY 4.0** (<https://www.gtk.fi/en/open-licence/>); attribution included in every `query_soil_fi` response.

### 1.7 Copernicus Sentinel Data (Copernicus Data Space Ecosystem)

- `get_vegetation_index_fi` uses Sentinel-2 L2A under the Copernicus free, full and open data policy; every response carries "Contains modified Copernicus Sentinel data, processed by the Copernicus Data Space Ecosystem."
- Each caller uses **their own** CDSE OAuth client (`X-Copernicus-Client-Id` / `X-Copernicus-Client-Secret`) and quota. Over streamable HTTP the server never falls back to a shared credential; the env variables `COPERNICUS_CLIENT_ID` / `COPERNICUS_CLIENT_SECRET` are read in stdio mode only.

### 1.8 Natural Resources Institute Finland (Luke)

- `get_forest_inventory_fi` uses the Multi-source National Forest Inventory (MS-NFI) raster maps of 2023 under **CC BY 4.0**. Every response carries "©Natural Resources Institute Finland, 2023. The Multi-source National Forest Inventory Raster Maps of 2023 (MS-NFI), CC BY 4.0." Values are satellite-based estimates with large per-pixel errors, and every response says so.

### 1.9 `fi-geo-mcp` Software License

- The `fi-geo-mcp` codebase itself is licensed under the **MIT License** (see `pyproject.toml`).

---

## 2. NLS Open API Terms of Use & Fair Usage

1. **Personal API Key (`NLS_API_KEY`):**
   - Users must register their own free personal API key via NLS OmaTili (`https://omatili.maanmittauslaitos.fi/`).
   - `fi-geo-mcp` MUST NEVER embed, ship, or hardcode a shared API key in source code, Docker images, tests, or documentation.
2. **Rate Limits & Respectful Client Behavior:**
   - NLS enforces per-key rate limits and returns HTTP `429 Too Many Requests` when exceeded.
   - `fi-geo-mcp` MUST NOT aggressively retry `429` responses in tight loops; instead it surfaces `UPSTREAM_RATE_LIMITED` with `retry_after_seconds` so the calling agent backs off.
   - `fi-geo-mcp` sends an honest `User-Agent` header (`fi-geo-mcp/<version>`).
3. **No Bulk Scraping:**
   - `query_geographic_names_fi` requires at least one filter (`name`, `bbox`, or `place_type`) and caps `limit <= 25` to prevent accidental bulk harvesting of the ~800,000-record register.

---

## 3. GDPR & Privacy Hygiene

- **Stateless / Zero PII Retention:** `fi-geo-mcp` stores no database, no user profiles, and no query history on disk.
- **No Sensitive Query Logging:** Street addresses or coordinates passed by users could represent personal home addresses (indirect PII under GDPR). Default `INFO` logging MUST NOT log raw user query strings, coordinates, or API keys; only sanitized operational events (tool name, HTTP status, latency) are emitted to `stderr`.
- **Credential Protection:** `NLS_API_KEY` is held in `pydantic.SecretStr`, transmitted via HTTP Basic Auth header (never URL query strings), and stripped by a log/error redaction filter.
