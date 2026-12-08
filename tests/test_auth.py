"""Auth0 JWT verification and protected Streamable HTTP tests."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from typing import Any

import httpx
import jwt
import pytest
import respx
from cryptography.hazmat.primitives.asymmetric import rsa

from fi_geo_mcp.auth import Auth0TokenVerifier
from fi_geo_mcp.config import Settings
from fi_geo_mcp.server import create_server
from tests.test_tool_schemas import TOOL_INPUT_MODELS

ISSUER_URL = "https://dmadegbola.eu.auth0.com/"
AUDIENCE = "https://fi-geo.dmadegbola.me/mcp"
JWKS_URL = f"{ISSUER_URL}.well-known/jwks.json"
MCP_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}


@pytest.fixture
def signing_material() -> tuple[dict[str, Any], Callable[..., str]]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk.update({"kid": "test-key", "use": "sig", "alg": "RS256"})

    def sign(**overrides: Any) -> str:
        now = int(time.time())
        claims = {
            "iss": ISSUER_URL,
            "aud": AUDIENCE,
            "sub": "auth0|test-user",
            "azp": "test-client",
            "iat": now,
            "exp": now + 300,
            "scope": "mcp:access",
        }
        claims.update(overrides)
        return jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": "test-key"})

    return jwk, sign


async def test_auth0_verifier_checks_signature_issuer_audience_and_expiry(
    respx_mock: respx.MockRouter,
    signing_material: tuple[dict[str, Any], Callable[..., str]],
) -> None:
    jwk, sign = signing_material
    route = respx_mock.get(JWKS_URL).mock(return_value=httpx.Response(200, json={"keys": [jwk]}))
    verifier = Auth0TokenVerifier(issuer_url=ISSUER_URL, audience=AUDIENCE)

    try:
        access_token = await verifier.verify_token(sign())
        assert access_token is not None
        assert access_token.client_id == "test-client"
        assert access_token.subject == "auth0|test-user"
        assert access_token.scopes == ["mcp:access"]
        assert access_token.resource == AUDIENCE

        assert await verifier.verify_token(sign(aud="https://another-api.example")) is None
        assert await verifier.verify_token(sign(iss="https://attacker.example/")) is None
        assert await verifier.verify_token(sign(exp=int(time.time()) - 120)) is None
        assert route.call_count == 1
    finally:
        await verifier.aclose()


async def test_streamable_http_requires_a_valid_auth0_bearer_token(
    respx_mock: respx.MockRouter,
    signing_material: tuple[dict[str, Any], Callable[..., str]],
) -> None:
    jwk, sign = signing_material
    respx_mock.get(JWKS_URL).mock(return_value=httpx.Response(200, json={"keys": [jwk]}))
    server = create_server(
        Settings(
            mcp_transport="streamable-http",
            mcp_auth_required=True,
            auth0_issuer_url=ISSUER_URL,
            auth0_audience=AUDIENCE,
            mcp_allowed_hosts=["test"],
            mcp_allowed_origins=["https://fi-geo.dmadegbola.me"],
        )
    )
    app = server.streamable_http_app()
    request = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/list",
        "params": {},
    }

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        metadata = await client.get("/.well-known/oauth-protected-resource/mcp")
        assert metadata.status_code == 200
        assert metadata.json()["authorization_servers"] == [ISSUER_URL]

        denied = await client.post("/mcp", headers=MCP_HEADERS, json=request)
        assert denied.status_code == 401

        accepted = await client.post(
            "/mcp",
            headers={
                **MCP_HEADERS,
                "Authorization": f"Bearer {sign()}",
                "Origin": "https://fi-geo.dmadegbola.me",
            },
            json=request,
        )
        assert accepted.status_code == 200
        assert len(accepted.json()["result"]["tools"]) == len(TOOL_INPUT_MODELS)

        wrong_audience = await client.post(
            "/mcp",
            headers={
                **MCP_HEADERS,
                "Authorization": f"Bearer {sign(aud='https://fi-geo.dmadegbola.me')}",
            },
            json=request,
        )
        assert wrong_audience.status_code == 401


def test_required_auth_rejects_missing_configuration() -> None:
    with pytest.raises(ValueError, match="AUTH0_ISSUER_URL and AUTH0_AUDIENCE"):
        create_server(Settings(mcp_transport="streamable-http", mcp_auth_required=True))


def test_required_auth_rejects_audience_that_differs_from_resource_url() -> None:
    with pytest.raises(ValueError, match="AUTH0_AUDIENCE must equal MCP_RESOURCE_URL"):
        create_server(
            Settings(
                mcp_transport="streamable-http",
                mcp_auth_required=True,
                auth0_issuer_url=ISSUER_URL,
                auth0_audience="https://fi-geo.dmadegbola.me",
                mcp_resource_url="https://fi-geo.dmadegbola.me/mcp",
            )
        )
