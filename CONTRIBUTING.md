# Contributing to `fi-geo-mcp`

Thank you for contributing to **`fi-geo-mcp`**, an open-source Model Context Protocol (MCP) server for Finnish open spatial data.

---

## Ways to Contribute

- **Report bugs & API drift:** Open an issue if an upstream Finnish API (NLS, Metsäkeskus, SYKE) changes a schema, endpoint, or rate-limit behavior.
- **Add Finnish open spatial datasets:** Contribute new read-only MCP tools for public `CC BY 4.0` Finnish datasets (e.g., FMI weather/hydrology, Väylävirasto transport networks, GTK geology, Digiroad).
- **Improve tests & documentation:** Add `respx` edge-case fixtures, CRS test vectors, MCP client snippets, or accessibility/SEO improvements to `site/`.

---

## Prerequisites & Local Setup (100% Docker-Only)

This repository uses a **100% Docker-only** workflow. You do **not** need Python, `pip`, `uv`, `pytest`, or `ruff` installed on your host machine—only:

- **Git**
- **Docker Engine / Docker Desktop** (with Compose v2)

```bash
# 1. Fork and clone the repository
git clone https://github.com/<your-username>/fi-geo-mcp.git
cd fi-geo-mcp

# 2. Create your local gitignored env file (optional for offline tests)
cp .env.example .env.local
# Add a free personal NLS_API_KEY from https://omatili.maanmittauslaitos.fi/ if running live NLS tests

# 3. Build the Python 3.12-slim Docker dev image
make build

# 4. Run the full quality gate (ruff lint + format check + offline & respx mocked pytest suite)
make check
```

### Common `Makefile` Commands

| Command | Purpose |
| :--- | :--- |
| `make build` | Build the `fi-geo-mcp:dev` Docker image |
| `make check` | Run `ruff check`, `ruff format --check`, and offline/mocked `pytest` |
| `make format` | Auto-fix lint issues and format code with `ruff` inside Docker |
| `make test` | Run offline unit, `respx` mocked, and transport tests |
| `make test-integration` | Run live NLS API smoke tests (requires `NLS_API_KEY` in `.env.local`) |
| `make run-stdio` | Run the MCP server over `stdio` inside Docker |
| `make run-http` | Run the stateless `streamable-http` server on `http://localhost:8000` (`/mcp` + `/health`) |
| `make shell` | Open an interactive bash shell inside the dev container |

*(VS Code and Cursor users can also reopen the folder in the included `.devcontainer/devcontainer.json`.)*

---

## Repository Structure

```text
src/fi_geo_mcp/
├── clients/          # Async httpx clients inheriting from BaseSpatialClient
├── schemas/          # Strict Pydantic v2 input/output models
├── tools/            # Thin MCP tool handlers with bounds checks and result caps
├── crs.py            # Cached pyproj (always_xy=True) transforms & Finland bounds
├── config.py         # Pydantic Settings + sys.stderr-only logging with secret redaction
├── errors.py         # Structured ToolErrorResponse & domain exceptions
├── resources.py      # Read-only MCP resources (fi-geo://crs/reference, fi-geo://sources)
└── server.py         # MCPServer wiring, CLI flags, /health, ToolAnnotations, prompts
tests/                # Offline CRS, respx mocked client/tool, transport, docs-site & integration tests
site/                 # Static technical documentation landing page (HTML/CSS + SEO assets)
docs/                 # Progressive-disclosure architecture, API, legal, security & testing specs
```

---

## Adding a New Spatial Provider or MCP Tool

To keep every tool predictable for AI agents and compliant with Finnish open-data licenses, new tools must follow these standards:

1. **Client (`src/fi_geo_mcp/clients/`):**
   - Inherit from `BaseSpatialClient` so timeouts, `follow_redirects=False`, User-Agent, and HTTP error mapping are consistent.
   - Keep clients stateless across requests so concurrent `streamable-http` users never share or leak credentials.
2. **Schemas (`src/fi_geo_mcp/schemas/`):**
   - Reuse `BBoxInput`, `DualCoordinate`, and `SupportedCRS` from `schemas/common.py`.
   - Enforce a hard upper `limit` cap (`<= 25`) and require at least one spatial or text filter (no unbounded full-dataset scans).
   - Include a non-removable `attribution` field matching the provider's license (e.g., `CC BY 4.0`).
3. **Tool Wiring (`src/fi_geo_mcp/server.py`):**
   - Decorate with `@mcp.tool(title=..., annotations=ToolAnnotations(...), structured_output=True)` and return a typed Pydantic model so the SDK emits `outputSchema` and `structuredContent`.
   - Never accept API keys as MCP tool arguments (use env vars for `stdio` and HTTP headers for `streamable-http`).
4. **Resources & Tests:**
   - Register the data source in `src/fi_geo_mcp/resources.py` (`fi-geo://sources`).
   - Add offline `respx` tests in `tests/` covering happy paths, empty results, out-of-Finland bounds, and upstream `429`/`5xx`/timeout errors.

---

## Engineering & Security Standards

- **Zero `stdout` pollution:** Never use `print()` in `src/`. All logging must go to `sys.stderr` so JSON-RPC frames over `stdio` stay intact.
- **Zero secret leakage:** Never commit `.env` / `.env.local` or hardcode API keys. Hold secrets in `pydantic.SecretStr` and pass upstream keys via headers (never URL query strings).
- **Formatting & linting:** Code must pass `make check` (`ruff` with 100-character line length + `pytest`).

---

## Pull Request & Commit Guidelines

1. Create a descriptive branch from `main` (e.g., `feat/fmi-weather-stations` or `fix/nls-empty-municipality`).
2. Use **Conventional Commits** (`feat(...)`, `fix(...)`, `docs(...)`, `test(...)`, `chore(...)`).
3. Keep PRs focused and atomic. If you change tool schemas, error codes, or endpoints, update the matching spec in `docs/` and `README.md`.
4. Confirm `make check` passes cleanly inside Docker before opening your PR.

---

## Security & License

- **Security:** Please do not open public issues for security vulnerabilities or leaked credentials. Contact the maintainer via [dmadegbola.me](https://dmadegbola.me) or GitHub private vulnerability reporting.
- **License:** By contributing, you agree that your contributions will be licensed under the [MIT License](./LICENSE).
