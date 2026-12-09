.PHONY: help build build-runtime docs eval-live eval-meaning eval-agent test test-integration lint lint-docs format typecheck check run run-stdio run-http run-prod stop-prod shell clean linkedin-screenshots stats-snapshot stats-dashboard

COMPOSE := docker compose
SERVICE := fi-geo-mcp
# Private usage stats live in a separate private repository; clone it here.
STATS_DIR ?= ../fi-geo-mcp-stats
STATS_RUN = docker run --rm --user "$$(id -u):$$(id -g)" -v "$(CURDIR)/scripts/stats:/scripts:ro" -v "$(abspath $(STATS_DIR)):/data"

help: ## Show available Docker-only commands
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

build: ## Build the Docker development image
	$(COMPOSE) build $(SERVICE)

build-runtime: ## Build the hardened production runtime image
	$(COMPOSE) -f docker-compose.prod.yml build $(SERVICE)

run-prod: ## Run the production runtime on localhost:8000 (private; requires an authenticated proxy)
	$(COMPOSE) -f docker-compose.prod.yml up -d --build $(SERVICE)

stop-prod: ## Stop the private production runtime
	$(COMPOSE) -f docker-compose.prod.yml down

test: ## Run offline unit and mocked HTTP (respx) tests inside Docker
	$(COMPOSE) run --rm --no-deps $(SERVICE) pytest -m "not integration"

test-integration: ## Run live NLS API integration tests inside Docker (requires NLS_API_KEY in .env or .env.local)
	$(COMPOSE) run --rm --no-deps $(SERVICE) pytest -m integration -v

lint: ## Run ruff linter and format check inside Docker
	$(COMPOSE) run --rm --no-deps $(SERVICE) ruff check src tests examples evals scripts/stats
	$(COMPOSE) run --rm --no-deps $(SERVICE) ruff format --check src tests examples evals scripts/stats

format: ## Auto-format code with ruff inside Docker
	$(COMPOSE) run --rm --no-deps $(SERVICE) ruff check --fix src tests examples evals scripts/stats
	$(COMPOSE) run --rm --no-deps $(SERVICE) ruff format src tests examples evals scripts/stats

lint-docs: ## Lint Markdown (README, docs/, CHANGELOG) with markdownlint inside Docker
	docker run --rm -v "$(CURDIR):/w:ro" -w /w -e npm_config_cache=/tmp/npm node:22-slim npx -y markdownlint-cli2@0.24.2 "**/*.md" "#node_modules"

typecheck: ## Run mypy on src inside Docker
	$(COMPOSE) run --rm --no-deps $(SERVICE) mypy src

check: lint lint-docs typecheck test ## Run lint, type check and tests inside Docker

eval-live: ## Run the 30 eval questions' reference calls against the live providers (uses keys from .env/.env.local)
	$(COMPOSE) run --rm --no-deps -T $(SERVICE) python evals/run.py live

eval-meaning: ## Check that live answers mean the right thing (status, limitations, distances, labels)
	$(COMPOSE) run --rm --no-deps -T $(SERVICE) python evals/run.py meaning

eval-agent: ## Ask Claude the 30 eval questions and score its tool calls (needs ANTHROPIC_API_KEY or OPENROUTER_API_KEY; costs credits)
	$(COMPOSE) run --rm --no-deps -T -e ANTHROPIC_API_KEY -e OPENROUTER_API_KEY $(SERVICE) sh -c "pip install -q --root-user-action=ignore 'anthropic>=1,<2' && python evals/run.py agent"

docs: ## Regenerate site/tools.html and site/datasets.html from the live schemas and catalogue
	$(COMPOSE) run --rm --no-deps $(SERVICE) python -m fi_geo_mcp.docs_gen site

run: run-stdio ## Alias for run-stdio (default MCP transport)

run-stdio: ## Run MCP server over stdio inside Docker (default transport)
	$(COMPOSE) run --rm -T --no-deps -e MCP_TRANSPORT=stdio $(SERVICE) python -m fi_geo_mcp.server --transport stdio

run-http: ## Run MCP server over stateless streamable-http on port 8000 inside Docker
	MCP_TRANSPORT=streamable-http $(COMPOSE) up $(SERVICE)

shell: ## Open an interactive bash shell inside the Docker container
	$(COMPOSE) run --rm --no-deps $(SERVICE) /bin/bash

clean: ## Remove stopped containers and local build/test caches
	$(COMPOSE) down --remove-orphans
	rm -rf .pytest_cache .ruff_cache

linkedin-screenshots: ## Capture the three LinkedIn PNGs inside the Playwright Docker image
	docker compose -f docker-compose.screenshots.yml run --build --rm linkedin-capture

stats-snapshot: ## Collect today's usage snapshot into STATS_DIR (default ../fi-geo-mcp-stats; STATS_TOKEN enables traffic)
	mkdir -p "$(STATS_DIR)"
	$(STATS_RUN) -e STATS_TOKEN -e GOATCOUNTER_CODE -e GOATCOUNTER_TOKEN python:3.12-slim python /scripts/snapshot.py --out /data

stats-dashboard: ## Rebuild STATS_DIR/dashboard.html from the snapshots (private; open it in a browser)
	$(STATS_RUN) python:3.12-slim python /scripts/dashboard.py /data
