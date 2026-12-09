# DevOps, Docker & Git Workflow — `fi-geo-mcp`

## 1. 100% Docker-Only Execution Mandate

- **Zero Host Dependencies:** The host machine requires **only** Git and Docker Engine / Docker Desktop (Compose v2).
- **Hard Ban:** Never install or execute `python`, `pip`, `uv`, `pytest`, `ruff`, `mypy`, or virtualenvs directly on the host machine.
- Every development, lint, format, test, and server-run action MUST run inside the `fi-geo-mcp` Docker container via `Makefile` targets.

---

## 2. Container Architecture

| File | Purpose |
| :--- | :--- |
| `Dockerfile` | Multi-stage `python:3.12-slim` image with `dev` target (includes `pytest`, `respx`, `ruff`) and lean `runtime` target. Runs as non-root `appuser` (UID 1000). Installs dependencies from `pyproject.toml` via Python 3.12 `tomllib` for optimal layer caching. |
| `docker-compose.yml` | Defines `fi-geo-mcp` service (`target: dev`), mounts repo at `/app`, loads optional `.env` and `.env.local`, exposes port `8000` for `streamable-http`, and sets `stdin_open: true` for `stdio`. |
| `docker-compose.prod.yml` | Uses the lean runtime image, binds port `8000` to localhost only, configures MCP host/origin allowlists and required Auth0 bearer auth, disables server-key fallback, and enables container hardening and resource limits. Public routing must provide HTTPS and rate limiting. |
| `.devcontainer/devcontainer.json` | Allows Cursor, VS Code, and Claude Code to attach directly to the `fi-geo-mcp` Compose service with Python & Ruff extensions preconfigured. |

---

## 3. Verbatim `Makefile` Commands

| Command | Action (Inside Docker) |
| :--- | :--- |
| `make build` | Build the `fi-geo-mcp:dev` Docker image. |
| `make build-runtime` | Build the hardened `fi-geo-mcp:runtime` production image. |
| `make run-prod` | Build and run the Auth0-protected runtime privately on `127.0.0.1:8000`; a public reverse proxy must provide TLS and rate limiting. |
| `make stop-prod` | Stop the private production runtime. |
| `make lint` | Run `ruff check src tests` and `ruff format --check src tests`. |
| `make format` | Auto-fix lint issues and format code with `ruff`. |
| `make test` | Run offline unit + `respx` mocked tests (`pytest -m "not integration"`). |
| `make test-integration` | Run live NLS API smoke tests (`pytest -m integration -v`; requires `NLS_API_KEY` in `.env`, `.env.local`, or the environment). |
| `make check` | Full quality gate: runs `make lint` + `make test`. |
| `make run` | Run MCP server over `stdio` transport (default). |
| `make run-http` | Run MCP server over `streamable-http` on `http://localhost:8000/mcp`. |
| `make shell` | Open an interactive `/bin/bash` shell inside the container. |
| `make clean` | Stop/remove containers and local `.pytest_cache` / `.ruff_cache`. |
| `make stats-snapshot` | Collect today's usage snapshot into `STATS_DIR` (default `../fi-geo-mcp-stats`); see §8. |
| `make stats-dashboard` | Rebuild `STATS_DIR/dashboard.html` from the snapshots; see §8. |

---

## 4. Git Workflow & Commit Standards

- **Branch Naming:** `<type>/task-<id>-<slug>` (e.g., `feat/task-1.1-crs-engine`, `chore/phase-0-init-repo`).
- **Commit Messages:** Strictly follow **Conventional Commits**:
  - `feat(crs): add ETRS-TM35FIN point and bbox transformations`
  - `test(geocoding): add respx fixtures for NLS search and reverse`
  - `docs(spec): align architecture with progressive disclosure layout`
  - `chore(docker): configure multi-stage python 3.12 dev image`
- **Atomic Commits:** One atomic commit per `docs/TASKS.md` item, updating the corresponding `[x]` checkbox in the same commit once `make check` passes.
- **Hard Bans:**
  - Never use `--no-verify` to bypass hooks/checks.
  - Never force-push `main`.
  - Never commit `.env` or any real `NLS_API_KEY`.

---

## 5. CI/CD Pipeline (`.github/workflows/ci.yml`)

Triggered on every push to `main` and every pull request:

1. `docker compose build fi-geo-mcp`
2. `docker compose run --rm --no-deps fi-geo-mcp ruff check src tests`
3. `docker compose run --rm --no-deps fi-geo-mcp ruff format --check src tests`
4. `docker compose run --rm --no-deps fi-geo-mcp pytest -m "not integration"`

## 6. Releases (`v*` tags)

A `vX.Y.Z` tag on `main` runs three workflows:

| Workflow | Publishes | Notes |
| --- | --- | --- |
| `release-pypi.yml` | `fi-geo-mcp` on PyPI (`uvx fi-geo-mcp`) | Trusted publishing (OIDC), environment `pypi`; fails if the tag and `pyproject.toml` version differ. |
| `release-docker.yml` | `ghcr.io/david-adegbola/fi-geo-mcp:{X.Y.Z, X.Y, latest}` | Multi-arch `runtime` target; the package is public. |
| `release-mcpb.yml` | `fi-geo-mcp.mcpb` on the GitHub Release | Packs `mcpb/` (uv runtime bundle that installs the PyPI package); creates the release if missing. |
| `release-pypi.yml` → `registry` job | Entry `io.github.david-adegbola/fi-geo-mcp` in the [MCP Registry](https://registry.modelcontextprotocol.io/) | Runs after PyPI publish, waits for the GHCR image, logs in with GitHub OIDC and publishes `server.json`. Ownership is proved by the `mcp-name` comment in `README.md` (shown on PyPI) and the image `LABEL`. |

Before tagging, bump the version in all of these (tests fail if the bundle and package disagree):

1. `pyproject.toml` and `src/fi_geo_mcp/__init__.py`
2. `mcpb/manifest.json` (`version`) and `mcpb/pyproject.toml` (`version` and the `fi-geo-mcp==X.Y.Z` pin)
3. `site/index.html` (JSON-LD `softwareVersion` and footer), the `/health` example in `README.md`
4. `CHANGELOG.md` and `CITATION.cff` (`version`, `date-released`)
   and `server.json` (`version`, the PyPI package `version` and the GHCR image tag)
5. Run `make eval-live` (every eval reference call against the real providers) and, before a
   minor or major release, `make eval-agent`. Commit `evals/results/<version>-*.json`. See `evals/README.md`.
6. Run `make docs` if tools, schemas or the catalogue changed (a test fails when `site/tools.html`, `site/datasets.html` or `site/limits.html` is stale)

**DOI per release (Zenodo):** enabled since v1.3.1. Each published GitHub Release is archived
on Zenodo with its own version DOI, using `CITATION.cff` for its metadata. The concept DOI
`10.5281/zenodo.24969296` (README badge, `CITATION.cff`, site footer) always resolves to the latest
version, so it does not change per release. Releases published before Zenodo was enabled
(v1.3.0 and earlier) have no DOI.

**Directory listings:** the MCP Registry is the source of truth; clients and aggregators read
it. Directories that need a manual submission (for example Smithery, Glama, PulseMCP, mcp.so)
are submitted by the repository owner with their own account, pointing at the README and
`server.json`.

After the workflows finish, check from clean containers that `uvx fi-geo-mcp@X.Y.Z` starts, that `docker pull` works without logging in, and that the `.mcpb` asset is on the release.

## 7. Stability rules for changes

The public promise is on the [limits page](https://david-adegbola.github.io/fi-geo-mcp/limits.html#versioning)
(Semantic Versioning). Before merging, classify the change:

| Change | Release type |
| --- | --- |
| Bug fix, doc fix, upstream workaround with the same fields | patch |
| New tool, new optional parameter, new returned field, new toolset | minor |
| Removing or renaming a tool, parameter, field, resource or prompt; making a parameter required; changing a field's meaning or units; tightening a limit | major |

- A field or tool to be removed is first marked deprecated in its description and in the
  changelog, at least one minor release before the major release that removes it.
- `tests/test_tool_schemas.py` pins the published input schemas to the Pydantic models;
  a diff in `site/tools.html` after `make docs` is the quickest way to see an interface change.

## 8. Private usage stats

A maintainer-only view of how many people install and look at fi-geo-mcp. It reads numbers
that services already publish or count; the MCP server sends nothing, so the privacy
promise on the limits page is unchanged.

| Source | Numbers | Needs |
| --- | --- | --- |
| PyPI (ClickHouse's public mirror of the PyPI BigQuery dataset) | Installs per day by country, installer, version and OS | nothing |
| GitHub API | Stars, forks, `.mcpb` release-asset downloads | nothing |
| GitHub traffic API | Views, unique visitors, clones, referrers, popular pages (GitHub keeps 14 days) | `STATS_TOKEN` |
| GHCR package page | Total Docker pulls (rounded above 1,000) | nothing |
| Zenodo | Downloads and views over all versions | nothing |
| GoatCounter (docs site, optional) | Visitors per day and per page; referrers, locations, browsers, OS and screen sizes per day (last 14 days of each run) | `GOATCOUNTER_CODE` + `GOATCOUNTER_TOKEN` |

`.github/workflows/stats.yml` runs daily at 05:17 UTC. It writes
`snapshots/YYYY-MM-DD.json` and a rebuilt `dashboard.html` to a **separate private
repository**, because this repository is public. Without `STATS_REPO` and `STATS_TOKEN` it
skips with a notice and writes nothing.

Setup (once):

1. Create a private repository, for example `fi-geo-mcp-stats`, **with a README** (checkout
   fails on an empty repository).
2. Create a fine-grained token with access to both repositories: **Administration: read** on
   `fi-geo-mcp` (traffic) and **Contents: read and write** on the stats repository.
3. In `fi-geo-mcp` settings, add the variable `STATS_REPO` (`owner/fi-geo-mcp-stats`) and the
   secret `STATS_TOKEN`.
4. Run the workflow once by hand with `pypi_days` = `3650` to backfill PyPI history.
5. Optional, for docs-site visitors: in GoatCounter create an API key with only **Read
   statistics**, and add it as the secret `GOATCOUNTER_TOKEN`. The variable `GOATCOUNTER_CODE`
   is the same one the Pages deploy uses for the counter. Without both, this source is skipped
   quietly. Calls stay under GoatCounter's 4 requests/second limit (about 70 per run).
   GoatCounter days follow the timezone set in the GoatCounter account (Europe/Helsinki), so
   its dates can differ from the UTC dates of the other sources around midnight. Requests use
   plain dates (`start=2026-12-08&end=2026-12-08`), which GoatCounter treats as whole,
   inclusive days; hour timestamps make it widen the range to every day they touch.

To view: pull the stats repository and open `dashboard.html`, or rebuild it locally with
`make stats-dashboard STATS_DIR=../fi-geo-mcp-stats`.

The dashboard shows people only: estimated PyPI installers, docs-site visitors, GitHub unique
visitors and referrers, and stars. PyPI keeps no user ID, so the snapshot groups downloads by
day, country, OS, installer and Python version (`pypi.clients`). A group counts as one person
when it used pip, uv, poetry, pdm, pipenv, hatch or pipx, did not run in CI, and fetched at
most two versions that day (`PERSON_MAX_VERSIONS` in `dashboard.py`). Mirrors, caches and
crawlers that fetch every release drop out. Two people with the same setup on the same day
count as one, so the number is a floor. Raw downloads, clones, Docker pulls, `.mcpb` and
Zenodo counts stay in the snapshots but are not shown.
