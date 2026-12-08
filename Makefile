.PHONY: help build build-runtime docs test test-integration lint format check run run-stdio run-http run-prod stop-prod shell clean

COMPOSE := docker compose
SERVICE := fi-geo-mcp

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
	$(COMPOSE) run --rm --no-deps $(SERVICE) ruff check src tests examples
	$(COMPOSE) run --rm --no-deps $(SERVICE) ruff format --check src tests examples

format: ## Auto-format code with ruff inside Docker
	$(COMPOSE) run --rm --no-deps $(SERVICE) ruff check --fix src tests examples
	$(COMPOSE) run --rm --no-deps $(SERVICE) ruff format src tests examples

check: lint test ## Run full lint + test verification inside Docker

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
