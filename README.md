# `fi-geo-mcp` — Finland Open-Data Spatial MCP Server

An open-source [Model Context Protocol (MCP)](https://modelcontextprotocol.io/) server in Python that gives AI agents structured, license-compliant access to Finnish open spatial data—starting with the **National Land Survey of Finland (Maanmittauslaitos / NLS)** OGC APIs and deterministic Finnish CRS transformations (`EPSG:3067` <-> `EPSG:4326`), with a modular architecture ready for **Metsäkeskus** (forestry) and **SYKE** (environmental) datasets in v2.

## Features (v1)

### MCP Tools
- **`transform_coordinates`** *(offline, no API key required)* — Convert single points or bounding boxes between `EPSG:4326` (WGS84) and `EPSG:3067` (ETRS-TM35FIN) using `pyproj` (`always_xy=True`, `densify_pts=21` for bounding boxes) with Finland envelope checks and axis-swap hints.
- **`geocode_place_fi`** — Search Finnish place names, street addresses, cadastral IDs, or TM35 map sheets via NLS Geocoding API v2, returning normalized dual coordinates (`WGS84` + `ETRS-TM35FIN`), municipality, source, confidence, and `CC BY 4.0` attribution.
- **`reverse_geocode_fi`** — Look up the nearest Finnish address or place from either `EPSG:4326` or `EPSG:3067` coordinates within Finland.
- **`query_geographic_names_fi`** — Query the NLS Geographic Names Register (`Nimistörekisteri`, ~800k places) via OGC API – Features v1 by name spelling, bounding box, or `placeType`, capped (`<= 25`) to protect LLM context windows, with optional compact GeoJSON output.
- **`query_forest_stands_fi`** *(no API key required)* — Query Finnish Forest Centre (**Metsäkeskus**) open forest stand data (`WFS 2.0.0` GeoJSON) by bounding box (`EPSG:4326` or `EPSG:3067`), returning stand area, tree species, fertility/development class, age, height, timber volume, and dual-CRS centroid.
- **`query_protected_areas_fi`** *(no API key required)* — Query Finnish Environment Institute (**SYKE**) INSPIRE Protected Sites / Natura 2000 areas (`WFS 2.0.0` GeoJSON) by bounding box (`EPSG:4326` or `EPSG:3067`).

### Read-Only MCP Resources
- **`fi-geo://crs/reference`** — Offline Finnish CRS reference (`EPSG:3067`, `EPSG:4326`, bounds, axis order).
- **`fi-geo://sources`** — Active v1 NLS APIs, auth requirements, `CC BY 4.0` licenses, and planned v2 sources.

---

## 100% Docker-Only Quickstart

Zero Python packages or virtual environments are required on your host machine—only **Git** and **Docker Compose v2**.

```bash
# 1. Copy environment template and add your free personal NLS API key
#    (register at https://omatili.maanmittauslaitos.fi/)
cp .env.example .env

# 2. Build the Docker development image
make build

# 3. Run ruff linting + offline unit & respx mocked tests inside Docker
make check
```

### Run over `stdio` (Claude Desktop / Cursor / Windsurf)

Add `fi-geo-mcp` to your MCP client configuration (using `docker run -i --rm`):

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
        "/absolute/path/to/fi-geo-mcp/.env",
        "fi-geo-mcp:dev"
      ]
    }
  }
}
```

### Run over `streamable-http` (Containerized Network Service)

```bash
make run-http
# Listens on http://localhost:8000/mcp
```

### Run Live NLS Integration Tests (Optional)

```bash
make test-integration
```

---

## Documentation & Architecture

- [AGENTS.md](./AGENTS.md) — Lean AI agent rulebook & routing index
- [docs/ARCHITECTURE.md](./docs/ARCHITECTURE.md) — Module boundaries, CRS & transport strategy, v2 extension points
- [docs/API_SPEC.md](./docs/API_SPEC.md) — Exact MCP tool/resource schemas & structured error codes
- [docs/DOMAIN_TAXONOMY.md](./docs/DOMAIN_TAXONOMY.md) — Finnish CRS bounds, NLS slugs, FI/SV/Saami glossary
- [docs/SECURITY_AND_THREAT_MODEL.md](./docs/SECURITY_AND_THREAT_MODEL.md) — Threat model, Basic Auth & secret redaction
- [docs/TESTING_STRATEGY.md](./docs/TESTING_STRATEGY.md) — Reference-city vectors, `respx` mocks & integration plan
- [site/index.html](./site/index.html) — Static technical documentation landing page (SEO, Open Graph, JSON-LD)

---

## Licensing & Attribution

- **Software:** [MIT License](./LICENSE)
- **Data Attribution:**
  - National Land Survey of Finland (**Maanmittauslaitos**), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  - Finnish Forest Centre (**Suomen metsäkeskus**), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  - Finnish Environment Institute (**SYKE**), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
