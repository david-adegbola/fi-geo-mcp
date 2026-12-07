# `fi-geo-mcp` — Finland Open-Data Spatial MCP Server

An open-source [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server in Python that gives AI agents structured, license-compliant access to Finnish open spatial data—covering the **National Land Survey of Finland (Maanmittauslaitos / NLS)**, **Finnish Forest Centre (Metsäkeskus)**, **Finnish Environment Institute (SYKE)**, and deterministic Finnish CRS transformations (`EPSG:3067` <-> `EPSG:4326`).

Supports **both** standard MCP transports (`stdio` and stateless `streamable-http`), typed `outputSchema` / `structuredContent`, `ToolAnnotations`, per-request `X-NLS-API-Key` header passthrough, and a `/health` endpoint for Docker/OCI deployments.

---

## Tools, Resources & Prompts

### MCP Tools (all read-only, idempotent, typed `outputSchema`)
- **`transform_coordinates`** *(offline, no API key)* — Single-point & densified (`densify_pts=21`) bounding-box transforms between `EPSG:4326` (WGS84) and `EPSG:3067` (ETRS-TM35FIN), with Finland envelope checks and swapped-axis hints.
- **`geocode_place_fi`** *(NLS Geocoding API v2)* — Search Finnish place names, street addresses (`sources=["interpolated-road-addresses"]`), cadastral IDs, or TM35 map sheets. Returns ranked candidates with dual coordinates (`WGS84` + `ETRS-TM35FIN`), municipality, source, confidence, and an ambiguity flag. Use `region` as context, `bbox` to restrict the area, or `near` to prioritize nearby candidates.
- **`reverse_geocode_fi`** *(NLS Geocoding API v2)* — Look up the nearest Finnish address/place from `EPSG:4326` or `EPSG:3067` coordinates within Finland.
- **`query_geographic_names_fi`** *(NLS OGC API Features v1)* — Query the ~800,000-entry Geographic Names Register (`Nimistörekisteri`) by spelling, bounding box, or `placeType`, capped (`<= 25`) with optional compact GeoJSON.
- **`query_forest_stands_fi`** *(Metsäkeskus WFS 2.0.0, no API key)* — Query open Finnish forest stands by bounding box for area, tree species, fertility/development class, age, height, timber volume, and dual-CRS centroid.
- **`query_protected_areas_fi`** *(SYKE INSPIRE WFS 2.0.0, no API key)* — Query Finnish Natura 2000 & nature conservation areas by bounding box.

### MCP Resources & Prompts
- **`fi-geo://crs/reference`** — Offline Finnish CRS reference (`EPSG:3067`, `EPSG:4326`, bounds, axis order).
- **`fi-geo://sources`** — Active data sources, endpoints, auth methods, and `CC BY 4.0` licenses.
- **`site_spatial_brief_fi`** *(Prompt)* — Structured multi-tool spatial brief for any Finnish location.

---

## Connecting Your MCP Client

Obtain a free personal NLS API key at [omatili.maanmittauslaitos.fi](https://omatili.maanmittauslaitos.fi/) (needed only for the 3 NLS tools; CRS, Metsäkeskus, and SYKE tools work without a key).

### Option A — Local (`stdio`)

Run locally via **`uvx fi-geo-mcp`** (once published to PyPI) or **Docker** (`docker run -i --rm`). Logs go strictly to `stderr`; `stdout` carries only JSON-RPC frames.

#### Claude Code (`claude mcp add`)
```bash
# Via uvx
claude mcp add fi-geo-mcp -e NLS_API_KEY=your-nls-key -- uvx fi-geo-mcp

# Via Docker (100% zero host Python dependencies)
claude mcp add fi-geo-mcp -- docker run -i --rm -e NLS_API_KEY=your-nls-key fi-geo-mcp:runtime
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
        "fi-geo-mcp:runtime"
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
        "--env-file",
        "/absolute/path/to/fi-geo-mcp/.env.local",
        "fi-geo-mcp:runtime"
      ]
    }
  }
}
```

---

### Option B — Remote (`streamable-http`)

Connect to the public `streamable-http` endpoint at `https://fi-geo.dmadegbola.me/mcp` once deployed, or run `make run-http` to self-host on port `8000`. Public HTTP requires Auth0 bearer authentication; your NLS key is a separate optional **`X-NLS-API-Key`** header so each caller can use their own quota. The VS Code Copilot example below is configured for the pre-registered Auth0 OAuth client; other clients must support pre-registered OAuth clients or be separately configured for this Auth0 tenant.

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

CLI flags (also supported inside `fi-geo-mcp:runtime`):
```bash
fi-geo-mcp --transport stdio
fi-geo-mcp --transport streamable-http --host 0.0.0.0 --port 8000
# Optional: --allow-env-key-fallback (allows HTTP fallback to server NLS_API_KEY)
```

Health check in HTTP mode:
```bash
curl -sf http://localhost:8000/health
# {"status":"ok","service":"fi-geo-mcp","version":"1.0.0"}
```

---

## Author, Contributing & Licensing

- **Author:** Developed by [David Adegbola](https://dmadegbola.me)
- **Contributing:** See [CONTRIBUTING.md](./CONTRIBUTING.md) for Docker-only setup, adding new Finnish spatial datasets, and PR guidelines.
- **Software:** [MIT License](./LICENSE)
- **Data Attribution:**
  - National Land Survey of Finland (**Maanmittauslaitos**), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  - Finnish Forest Centre (**Suomen metsäkeskus**), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  - Finnish Environment Institute (**SYKE**), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
