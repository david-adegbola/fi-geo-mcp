# Deployment Handoff

Updated: 2026-12-08

Read this first when continuing deployment work in another agent/session. Follow
[`AGENTS.md`](../AGENTS.md) as the repository's source of truth.

## Goal

Deploy `fi-geo-mcp` as an authenticated remote Streamable HTTP MCP server at
`https://fi-geo.dmadegbola.me/mcp`, while preserving local `stdio` operation.
The first intended OAuth client is VS Code Copilot. The user will perform cloud
console and DNS actions.

## Current status

- **No public deployment exists yet.** No OCI VM was successfully created, no
  DNS records were changed, and no Azure resources were created.
- The user selected OCI `VM.Standard.A1.Flex`, Ubuntu 24.04 Minimal aarch64,
  1 OCPU / 6 GB RAM, with Shielded Instance disabled. OCI provisioning failed
  with an A1 capacity error in availability domain AD-1 in Sweden.
- The user has not made a final hosting choice. Recommendation so far:
  retry OCI A1 capacity if desired; if unavailable, prefer Azure Container Apps
  over the constrained E2.1.Micro fallback. Google Cloud Run is another managed
  container option.
- The working tree is **uncommitted on branch `main`**. Preserve all existing
  changes; do not reset or discard them.
- `.env.local` exists and is ignored. It has not been read or copied into
  production. Never inspect, print, commit, or deploy it.

## Implemented and locally verified

- Auth0 RS256 JWT verification, bounded JWKS retrieval/cache, issuer/audience
  validation, and fail-closed required-auth setup.
- Streamable HTTP request-body cap, Host/Origin checks, bounded upstream JSON
  responses, and corresponding tests.
- Hardened OCI-oriented production Compose service: loopback-only port 8000,
  runtime image, non-root/read-only container setup, dropped capabilities,
  resource limits, Auth0 required, and no shared server-side NLS key fallback.
- README and security/API/deployment documentation updated. README includes a
  VS Code Copilot portable config example with a placeholder OAuth client ID.
- Production Compose allows only the domain as an Origin. `/mcp` has no CORS
  support, so browser clients (vscode.dev) are out of scope; VS Code desktop is
  the target client.
- `AUTH0_AUDIENCE` must equal `MCP_RESOURCE_URL` (`https://fi-geo.dmadegbola.me/mcp`).
  The server refuses to start otherwise and validates the token resource
  (`validate_token_resource=True`). Reason: MCP clients send the advertised
  resource URL as RFC 8707 `resource`, and Auth0 issues an RS256 JWT only for a
  matching API identifier.
- Latest checks passed:
  - `make check`: 71 passed, 4 deselected.
  - `docker compose -f docker-compose.prod.yml config --quiet`
  - `git diff --check`

Relevant files:

- [`src/fi_geo_mcp/auth.py`](../src/fi_geo_mcp/auth.py)
- [`src/fi_geo_mcp/server.py`](../src/fi_geo_mcp/server.py)
- [`docker-compose.prod.yml`](../docker-compose.prod.yml)
- [`Makefile`](../Makefile)
- [`README.md`](../README.md)
- [`docs/SECURITY_AND_THREAT_MODEL.md`](./SECURITY_AND_THREAT_MODEL.md)
- [`docs/DEVOPS_AND_GIT.md`](./DEVOPS_AND_GIT.md)

## Auth0 state and unresolved check

- Auth0 issuer configured: `https://dmadegbola.eu.auth0.com/`.
- Expected API audience: `https://fi-geo.dmadegbola.me/mcp`. **User action
  required:** the previously created Auth0 API used `https://fi-geo.dmadegbola.me`,
  which Auth0 cannot rename. Create a new RS256 API with identifier
  `https://fi-geo.dmadegbola.me/mcp`, and in tenant settings enable the Resource
  Parameter Compatibility Profile (or set that API as the tenant Default
  Audience). Without this, login succeeds but every MCP call returns 401.
- Protected resource URL: `https://fi-geo.dmadegbola.me/mcp`.
- The user manually created the Auth0 API after the Auth0 MCP tool lacked
  resource-server permissions. The API identifier and RS256 setting have not
  been independently verified in the dashboard.
- A dedicated Auth0 Native app for VS Code Copilot was created, with callback
  URIs `http://127.0.0.1:33418/` and `https://vscode.dev/redirect` (the vscode.dev
  one is now unused and can be removed), and public
  client auth (`token_endpoint_auth_method=none`). Do not use a client secret.
  Retrieve its client ID from Auth0 if needed; do not put user-specific values
  into public project documentation.
- **Still unverified:** Auth0's `audience` convention versus MCP OAuth's
  RFC 8707 `resource` parameter. A successful authenticated
  `transform_coordinates` call against the live endpoint proves the token
  passed the server's audience check. Health checks and login success alone do
  not.
- For an `mcp-remote` diagnostic, use a registered Native client (prefer a
  separate test client), register its exact local callback URI, and pass
  `--authorize-param audience=https://fi-geo.dmadegbola.me/mcp` with
  `--static-oauth-client-info`. Do not enable open Auth0 Dynamic Client
  Registration just for this test. Only try `--disable-resource-parameter` if
  Auth0 explicitly rejects `resource`.
- The verifier intentionally does not log token contents or JWT rejection
  details. Never paste an access token into chat or an online JWT decoder.

## Deployment decision path

### If retrying OCI

1. Retry A1 in another availability domain if available, leave fault domain
   unspecified, or wait for capacity. Do not assume changing regions preserves
   Always Free eligibility.
2. Verify the selected VCN/subnet is public and has an Internet Gateway route.
   The creation form had public IPv4 assignment enabled; IPv6 was disabled,
   which is fine.
3. Use a reserved public IP for DNS. Allow inbound SSH only from the user's IP,
   and ports 80/443 publicly. Never expose port 8000.
4. On the VPS, run Docker Compose checks and `make run-prod`. The production
   service binds port 8000 to loopback. A public HTTPS reverse proxy is still
   needed.
5. Caddy can provide HTTPS, but **Caddy alone does not provide IP rate
   limiting**. Add Cloudflare/another edge limit or use a rate-limiting proxy
   before public launch.
6. Add the Namecheap A record `fi-geo` to the reserved IPv4 only after the
   service and proxy are ready.

### If switching to Azure Container Apps

1. No ACA-specific deployment configuration has been created or validated yet;
   the current production Compose file is OCI/VPS-oriented.
2. Build/deploy the Docker runtime image to ACA, use Linux, external HTTPS
   ingress on target port 8000, and start with 0.5 vCPU / 1 GiB RAM.
3. Set minimum replicas to 1 to avoid scale-to-zero cold starts; this uses
   Azure credits continuously. Set a budget alert and check credit expiry.
4. Supply the Auth0 issuer, audience, and protected resource URL as
   environment settings. Update `MCP_ALLOWED_HOSTS` for the ACA hostname and
   final custom domain. Do not set a server-side NLS API key.
5. Configure and validate `fi-geo.dmadegbola.me` as an ACA custom domain, then
   add the DNS records ACA requires. The exact DNS target/verification records
   must come from the Azure portal for the created app.
6. ACA provides managed HTTPS ingress, but an edge rate limit is still an
   outstanding production hardening item.

## Non-negotiable repository constraints

- Follow [`AGENTS.md`](../AGENTS.md) and read only task-relevant `docs/` files.
- Docker-only development/deployment: never run host `python`, `pip`, `uv`,
  `pytest`, `ruff`, or `mypy`. Use the Makefile/Compose commands.
- Never expose `NLS_API_KEY`; callers may supply it per request in
  `X-NLS-API-Key`. Do not configure a shared production key.
- No production launch until Auth0 token audience validation and public HTTPS
  routing/rate limiting have been tested.
- Do not commit `.env`, `.env.local`, Auth0 client secrets, or SSH private keys.
