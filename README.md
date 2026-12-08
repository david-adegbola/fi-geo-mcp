# `fi-geo-mcp` — Finland Open-Data Spatial MCP Server

<!-- mcp-name: io.github.david-adegbola/fi-geo-mcp -->

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24969296.svg)](https://doi.org/10.5281/zenodo.24969296)

An open-source [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server in Python that gives AI agents structured, license-compliant access to Finnish open spatial data—covering the **National Land Survey of Finland (NLS)**, **Finnish Forest Centre (Metsäkeskus)**, **Natural Resources Institute Finland (Luke)**, **Finnish Environment Institute (SYKE)**, **Finnish Heritage Agency (Museovirasto)**, **Geological Survey of Finland (GTK)**, **Finnish Meteorological Institute (FMI)**, the national open data catalogue **avoindata.suomi.fi** and **Copernicus Sentinel-2**, plus offline Finnish CRS transformations (`EPSG:3067` <-> `EPSG:4326`), geometry operations, SVG maps and export.

Supports **both** standard MCP transports (`stdio` and stateless `streamable-http`), typed `outputSchema` / `structuredContent`, `ToolAnnotations`, per-request `X-NLS-API-Key` header passthrough, and a `/health` endpoint for Docker/OCI deployments.

**New here?** Follow [Start in 5 minutes](https://david-adegbola.github.io/fi-geo-mcp/start.html): install uv, paste one config snippet, ask a test question, check the answer. No API key needed.

## What you can ask

Paste these into a connected client. *No key* = works out of the box; *NLS key* = needs a free [NLS key](https://omatili.maanmittauslaitos.fi/). Without a key, give coordinates or a well-known place; area tools accept a point with a radius.

| Task | Example question | Needs |
| --- | --- | --- |
| Home and plot | Screen the plot at 61.4981 N, 23.7610 E for building restrictions within 300 m. | No key |
| Home and plot | Is the ground under 60.2250 N, 25.0200 E peat or clay? | No key |
| Home and plot | Which property is at Kirkkokatu 1, Helsinki, and how big is it? | NLS key |
| Forest | Describe the forest within 500 m of 63.10 N, 29.98 E: species, age and volume. | No key |
| Forest | Have any harvest notices been filed around Koli (63.10 N, 29.98 E)? | No key |
| Forest | How did the vegetation index of this field change over the summer? | Copernicus account |
| Nature and heritage | Are there Natura 2000 sites within 2 km of 60.30 N, 24.50 E (Nuuksio)? | No key |
| Nature and heritage | Which protected buildings and ancient monuments are around Senaatintori? | No key |
| Water and terrain | Is Kauppatori in Helsinki (60.1675 N, 24.9530 E) inside a 1-in-100-year sea flood zone? | No key |
| Water and terrain | How much snow is there in Rovaniemi right now? | No key |
| Water and terrain | How steep is the slope at the top of Koli, and which way does it face? | NLS key |
| Maps and export | Draw property 49-452-2-1321 on a map with any constraints on it. | NLS key |
| Maps and export | Export the forest stands around 63.10 N, 29.98 E as CSV. | No key |

Terms such as bbox, EPSG:3067, RKY or MS-NFI are explained in the [glossary](https://david-adegbola.github.io/fi-geo-mcp/#glossary).

---

## Tools, Resources & Prompts

### MCP Tools (all read-only, idempotent, typed `outputSchema`)

#### Locate

- **`transform_coordinates`** *(offline, no API key)* — Single-point & densified (`densify_pts=21`) bounding-box transforms between `EPSG:4326` (WGS84) and `EPSG:3067` (ETRS-TM35FIN), with Finland envelope checks and swapped-axis hints.
- **`geocode_place_fi`** *(NLS Geocoding API v2)* — Search Finnish place names, street addresses (`sources=["interpolated-road-addresses"]`), cadastral IDs, or TM35 map sheets. Returns ranked candidates with dual coordinates (`WGS84` + `ETRS-TM35FIN`), municipality, source, confidence, and an ambiguity flag. Use `region` as context, `bbox` to restrict the area, or `near` to prioritize nearby candidates.
- **`reverse_geocode_fi`** *(NLS Geocoding API v2)* — Look up the nearest Finnish address/place from `EPSG:4326` or `EPSG:3067` coordinates within Finland.
- **`query_geographic_names_fi`** *(NLS OGC API Features v1)* — Query the ~800,000-entry Geographic Names Register (`Nimistörekisteri`) by spelling, bounding box, or `placeType`, capped (`<= 25`) with optional compact GeoJSON.
- **`lookup_property_fi`** *(NLS cadastral register; your NLS API key)* — A property by ID (`49-452-2-1321`) or by point: its parcels with area and centroid, optional boundaries. No owner data.
- **`search_datasets_fi`** *(avoindata.suomi.fi, no API key)* — Search the national open data catalogue for datasets and APIs; metadata only.

#### Forest

- **`query_forest_stands_fi`** *(Metsäkeskus WFS, no API key)* — Forest stands by bounding box: area, tree species, fertility/development class, age, height, timber volume, dual-CRS centroid.
- **`query_harvest_notices_fi`** *(Metsäkeskus WFS, no API key)* — Forest-use declarations (harvest notices) with cutting method, dates and area.
- **`query_key_habitats_fi`** *(Metsäkeskus WFS, no API key)* — Forest Act key habitats and other valuable habitats with cutting restrictions.
- **`get_forest_inventory_fi`** *(Luke MS-NFI 2023, no API key)* — Satellite-based forest estimates at any point (16 m pixels, small window): land and site class, age, height, diameter, basal area, canopy cover, volume by species. Covers forests without stand data.

#### Context

- **`query_protected_areas_fi`** *(SYKE WFS, no API key)* — Natura 2000 and nature conservation areas.
- **`query_heritage_sites_fi`** *(Museovirasto WFS, no API key)* — Ancient monuments, RKY areas, protected buildings and World Heritage sites.
- **`query_soil_fi`** *(GTK soil map, no API key)* — Soil type polygons (1:200 000 nationwide or 1:20 000), with a peat/mineral class; built-up areas show as `unmapped`.
- **`query_groundwater_flood_fi`** *(SYKE WFS, no API key)* — Groundwater areas and river/sea flood hazard zones (1/20, 1/100, 1/1000 years).
- **`get_site_constraints_fi`** *(SYKE, Metsäkeskus, Museovirasto; no API key)* — One-call screening of protected areas, key habitats, heritage, groundwater, flood zones and watercourses, with per-layer warnings.
- **`get_ground_conditions_fi`** *(FMI open data, no API key)* — Nearest-station snow depth and daily weather, plus a 48-hour forecast.

#### Analyse

- **`run_geo_operation_fi`** *(offline)* — Area, length, distance, buffer or intersection on GeoJSON in Finland (planar EPSG:3067).
- **`get_terrain_fi`** *(NLS 2 m elevation model; your NLS API key)* — Elevation, slope and aspect at a point, or relief, slope classes and aspect shares over a bbox up to 10 km a side. No raw raster.
- **`get_vegetation_index_fi`** *(Copernicus Data Space; your own OAuth client)* — Sentinel-2 NDVI time series for a polygon up to 25 km², clouds masked. Send `X-Copernicus-Client-Id` / `X-Copernicus-Client-Secret`.

#### Output

- **`render_map_fi`** *(offline)* — Static SVG map of GeoJSON features with labels, scale bar and attributions.
- **`export_fi`** *(offline)* — GeoJSON or CSV (with WKT) export of features.
- **`get_crs_reference_fi`**, **`get_data_sources_fi`** *(offline)* — The two resources below as tools, for clients without resource support.

### MCP Resources & Prompts

- **`fi-geo://crs/reference`** — Offline Finnish CRS reference (`EPSG:3067`, `EPSG:4326`, bounds, axis order).
- **`fi-geo://sources`** — Active data sources, endpoints, auth methods, and `CC BY 4.0` licenses.
- **Prompts (slash commands in Claude Code, Claude Desktop, VS Code and others):**
  - `site_spatial_brief_fi` (`location`, `radius_km`) — full spatial brief for a Finnish location.
  - `plot_screening_fi` (`location`, `radius_m`) — desk screening of a plot: constraints, soil, terrain, property.
  - `forest_check_fi` (`location`, `radius_m`) — stands, satellite estimates, key habitats, harvest notices.
  - `flood_soil_check_fi` (`location`, `radius_m`) — flood zones, groundwater, soil, elevation, snow and weather.
  - `property_map_fi` (`property_id`) — property parcels, constraints and an SVG map (NLS key).

### Toolsets and answer size

- **Toolsets:** load only what a task needs. `core` (place search, coordinates, catalogue) is always on; add `forest`, `environment`, `property` or `analysis`. Set `FI_GEO_TOOLSETS=forest,environment` in the server's environment, or over HTTP append `?toolsets=forest,environment` to the MCP URL. Unset means all 23 tools.
- **Provenance:** every networked answer carries `provenance` (server version, retrieval time, source ids, request count). Pass `response_format: "detailed"` to any networked tool to also get each upstream request URL and status, for citing or repeating the query.

---

## Connecting Your MCP Client

### One-click install

[![Install in VS Code](https://img.shields.io/badge/VS_Code-Install_fi--geo--mcp-0098FF?style=flat-square&logo=visualstudiocode&logoColor=white)](https://insiders.vscode.dev/redirect/mcp/install?name=fi-geo-mcp&config=%7B%22type%22%3A%22stdio%22%2C%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22fi-geo-mcp%22%5D%7D)
[![Install in VS Code Insiders](https://img.shields.io/badge/VS_Code_Insiders-Install_fi--geo--mcp-24bfa5?style=flat-square&logo=visualstudiocode&logoColor=white)](https://insiders.vscode.dev/redirect/mcp/install?name=fi-geo-mcp&config=%7B%22type%22%3A%22stdio%22%2C%22command%22%3A%22uvx%22%2C%22args%22%3A%5B%22fi-geo-mcp%22%5D%7D&quality=insiders)
[![Install in Cursor](https://cursor.com/deeplink/mcp-install-dark.svg)](https://cursor.com/en/install-mcp?name=fi-geo-mcp&config=eyJjb21tYW5kIjoidXZ4IiwiYXJncyI6WyJmaS1nZW8tbWNwIl19)

- **VS Code and Cursor:** the buttons add `uvx fi-geo-mcp` to your client; you need [uv](https://docs.astral.sh/uv/) installed.
- **Claude Desktop:** download [`fi-geo-mcp.mcpb`](https://github.com/david-adegbola/fi-geo-mcp/releases/latest/download/fi-geo-mcp.mcpb) and open it (or drag it onto **Settings → Extensions**). Claude Desktop sets up Python itself; the extension settings have an optional field for your NLS key. The bundle is built from `mcpb/` on every release.

Obtain a free personal NLS API key at [omatili.maanmittauslaitos.fi](https://omatili.maanmittauslaitos.fi/) (needed only for the 5 NLS tools: geocoding, reverse geocoding, geographic names, property lookup and terrain; all other tools except NDVI work without a key).

### Option A — Local (`stdio`)

Run locally with **`uvx fi-geo-mcp`** (from PyPI; needs [uv](https://docs.astral.sh/uv/)) or with **Docker** using the published image `ghcr.io/david-adegbola/fi-geo-mcp:latest`. Logs go strictly to `stderr`; `stdout` carries only JSON-RPC frames.

#### Claude Code (`claude mcp add`)

```bash
# Via uvx
claude mcp add fi-geo-mcp -e NLS_API_KEY=your-nls-key -- uvx fi-geo-mcp

# Via Docker (no Python needed on your machine)
claude mcp add fi-geo-mcp -e NLS_API_KEY=your-nls-key -- docker run -i --rm -e NLS_API_KEY ghcr.io/david-adegbola/fi-geo-mcp:latest
```

#### Cursor (`.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "fi-geo-mcp": {
      "command": "docker",
      "args": [
        "run",
        "-i",
        "--rm",
        "-e",
        "NLS_API_KEY",
        "ghcr.io/david-adegbola/fi-geo-mcp:latest"
      ],
      "env": {
        "NLS_API_KEY": "your-nls-key"
      }
    }
  }
}
```

*(Or replace `"command": "uvx"` and `"args": ["fi-geo-mcp"]`.)*

#### VS Code (`.vscode/mcp.json`)

```json
{
  "servers": {
    "fi-geo-mcp": {
      "type": "stdio",
      "command": "uvx",
      "args": ["fi-geo-mcp", "--transport", "stdio"],
      "env": {
        "NLS_API_KEY": "${input:nlsApiKey}"
      }
    }
  },
  "inputs": [
    {
      "id": "nlsApiKey",
      "type": "promptString",
      "description": "National Land Survey of Finland (NLS) Open Data API Key",
      "password": true
    }
  ]
}
```

#### Claude Desktop (`claude_desktop_config.json`) & Windsurf

```json
{
  "mcpServers": {
    "fi-geo-mcp": {
      "command": "docker",
      "args": [
        "run",
        "-i",
        "--rm",
        "-e",
        "NLS_API_KEY",
        "ghcr.io/david-adegbola/fi-geo-mcp:latest"
      ],
      "env": {
        "NLS_API_KEY": "your-nls-key"
      }
    }
  }
}
```

---

### Option B — Remote (`streamable-http`)

> **Not live yet.** The hosted endpoint `https://fi-geo.dmadegbola.me/mcp` is not deployed, so the examples below do not work against it today. To use HTTP now, self-host (`make run-http`, or `docker run -p 8000:8000 ghcr.io/david-adegbola/fi-geo-mcp:latest --transport streamable-http`) and replace the URL with your own host. That command answers on `http://localhost:8000/mcp`; to serve another host name, add `-e MCP_ALLOWED_HOSTS='["your-host:8000"]'` (DNS-rebinding protection rejects unknown `Host` headers with 421).

Once the hosted endpoint is live: Public HTTP requires Auth0 bearer authentication; your NLS key is a separate optional **`X-NLS-API-Key`** header so each caller can use their own quota. The VS Code Copilot example below is configured for the pre-registered Auth0 OAuth client; other clients must support pre-registered OAuth clients or be separately configured for this Auth0 tenant.

#### Claude Code (`claude mcp add`)

```bash
claude mcp add --transport http fi-geo-mcp https://fi-geo.dmadegbola.me/mcp \
  --header "X-NLS-API-Key: your-nls-key"
```

#### CLI via `npx` (`mcp-remote`)

```bash
npx -y mcp-remote https://fi-geo.dmadegbola.me/mcp --header "X-NLS-API-Key:your-nls-key"
```

#### Direct HTTP — Cursor (`.cursor/mcp.json`) & Windsurf

```json
{
  "mcpServers": {
    "fi-geo-mcp": {
      "url": "https://fi-geo.dmadegbola.me/mcp",
      "headers": {
        "X-NLS-API-Key": "your-nls-key"
      }
    }
  }
}
```

#### VS Code Copilot (remote HTTP)

In **Chat: Open Customizations → MCP Servers**, add an HTTP server for `https://fi-geo.dmadegbola.me/mcp`. For manual Copilot Global configuration, use the portable `mcpServers` format and the Auth0 Native application's public client ID:

```json
{
  "mcpServers": {
    "fiGeo": {
      "type": "http",
      "url": "https://fi-geo.dmadegbola.me/mcp",
      "oauthClientId": "<Auth0 VS Code Native client ID>",
      "headers": {
        "X-NLS-API-Key": "${NLS_API_KEY}"
      }
    }
  }
}
```

The Native application must allow the VS Code desktop redirect URI `http://127.0.0.1:33418/`. VS Code in the browser (vscode.dev) is not supported. Set `NLS_API_KEY` in the environment of the Copilot host; the header is optional and only needed for NLS tools. Do not put the key directly in the config or commit a populated configuration file.

---

## 100% Docker-Only Development & Hosting

Zero Python packages or virtualenvs are installed on the host machine—only **Git** and **Docker Compose v2**.

```bash
cp .env.example .env.local   # add your personal NLS_API_KEY
make build                   # build Python 3.12-slim dev image
make check                   # ruff check + ruff format --check + offline/mocked pytest
make test-integration        # live NLS API integration tests (uses .env.local)
make run-stdio               # run MCP server over stdio inside Docker
make run-http                # run stateless streamable-http on :8000 (/mcp + /health)
```

CLI flags (the same flags work as arguments to the Docker image):

```bash
fi-geo-mcp --transport stdio
fi-geo-mcp --transport streamable-http --port 8000   # binds 127.0.0.1; add --host 0.0.0.0 to expose it
# Optional: --allow-env-key-fallback (allows HTTP fallback to server NLS_API_KEY)
```

Health check in HTTP mode:

```bash
curl -sf http://localhost:8000/health
# {"status":"ok","service":"fi-geo-mcp","version":"1.4.0"}
```

---

## How to cite

Cite the software with its DOI, [10.5281/zenodo.24969296](https://doi.org/10.5281/zenodo.24969296) (always resolves to the latest version; each release also has its own DOI on Zenodo), or with [`CITATION.cff`](./CITATION.cff) (GitHub shows it under **Cite this repository**), and cite each data source your answer came from: the [dataset reference](https://david-adegbola.github.io/fi-geo-mcp/datasets.html) gives citation text per source, and every networked answer's `provenance` lists its sources and retrieval date. Per-call limits, upstream quotas, logging and the versioning promise are on the [limits and privacy page](https://david-adegbola.github.io/fi-geo-mcp/limits.html); every tool's parameters are in the [tool reference](https://david-adegbola.github.io/fi-geo-mcp/tools.html).

## Documentation

- **Using fi-geo-mcp:** the [site](https://david-adegbola.github.io/fi-geo-mcp/): [quickstart](https://david-adegbola.github.io/fi-geo-mcp/start.html), [worked examples](https://david-adegbola.github.io/fi-geo-mcp/examples.html), [tool reference](https://david-adegbola.github.io/fi-geo-mcp/tools.html), [dataset reference](https://david-adegbola.github.io/fi-geo-mcp/datasets.html), [guides](https://david-adegbola.github.io/fi-geo-mcp/guides.html), [limits, privacy and versioning](https://david-adegbola.github.io/fi-geo-mcp/limits.html).
- **Suomeksi / På svenska:** [etusivu ja esimerkit](https://david-adegbola.github.io/fi-geo-mcp/fi/) · [startsida och exempel](https://david-adegbola.github.io/fi-geo-mcp/sv/).
- **Changing fi-geo-mcp:** [`docs/`](./docs/README.md) (architecture, API spec, testing, releases, stability rules) and [AGENTS.md](./AGENTS.md).

## Author, Contributing & Licensing

- **Author:** Developed and maintained by [David Adegbola](https://dmadegbola.me)
- **Contributing:** See [CONTRIBUTING.md](./CONTRIBUTING.md) for Docker-only setup, adding new Finnish spatial datasets, and PR guidelines.
- **Software:** [MIT License](./LICENSE)
- **Data Attribution:**
  - National Land Survey of Finland (**Maanmittauslaitos**), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  - Finnish Forest Centre (**Suomen metsäkeskus**), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  - Finnish Environment Institute (**SYKE**), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
