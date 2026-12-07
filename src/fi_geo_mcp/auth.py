"""Auth0 JWT verification for the Streamable HTTP MCP resource server."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any
from urllib.parse import urlparse

import httpx
import jwt
from mcp.server.auth.provider import AccessToken

logger = logging.getLogger("fi_geo_mcp.auth")
MAX_JWKS_RESPONSE_BYTES = 1024 * 1024
JWKS_CACHE_SECONDS = 3600
JWKS_REFRESH_COOLDOWN_SECONDS = 30


class Auth0TokenVerifier:
    """Verify Auth0 RS256 access tokens against issuer, audience, and JWKS."""

    def __init__(self, *, issuer_url: str, audience: str) -> None:
        issuer = issuer_url.rstrip("/") + "/"
        parsed_issuer = urlparse(issuer)
        if (
            parsed_issuer.scheme != "https"
            or not parsed_issuer.netloc
            or parsed_issuer.path != "/"
            or parsed_issuer.query
            or parsed_issuer.fragment
        ):
            raise ValueError("Auth0 issuer must be an HTTPS origin without a path.")
        if not audience.strip():
            raise ValueError("Auth0 audience must not be empty.")

        self.issuer_url = issuer
        self.audience = audience
        self._jwks_url = f"{issuer}.well-known/jwks.json"
        self._http: httpx.AsyncClient | None = None
        self._jwks: list[dict[str, Any]] = []
        self._jwks_fetched_at = 0.0
        self._jwks_lock = asyncio.Lock()

    async def verify_token(self, token: str) -> AccessToken | None:
        """Return verified MCP access-token metadata, or None for invalid credentials."""
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError:
            return None

        kid = header.get("kid")
        if header.get("alg") != "RS256" or not isinstance(kid, str) or not kid:
            return None

        try:
            jwks = await self._load_jwks()
            jwk = self._find_jwk(jwks, kid)
            if jwk is None:
                jwks = await self._load_jwks(force_refresh=True)
                jwk = self._find_jwk(jwks, kid)
            if jwk is None:
                return None
            signing_key = jwt.PyJWK.from_dict(jwk, algorithm="RS256").key
            claims = jwt.decode(
                token,
                signing_key,
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer_url,
                leeway=30,
                options={"require": ["aud", "exp", "iat", "iss", "sub"]},
            )
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("Auth0 token verification unavailable (%s)", type(exc).__name__)
            return None
        except jwt.PyJWTError:
            return None

        subject = claims.get("sub")
        client_id = claims.get("azp") or claims.get("client_id") or subject
        if not isinstance(subject, str) or not isinstance(client_id, str):
            return None

        raw_scope = claims.get("scope", "")
        scopes = raw_scope.split() if isinstance(raw_scope, str) else []
        return AccessToken(
            token=token,
            client_id=client_id,
            scopes=scopes,
            expires_at=int(claims["exp"]),
            resource=self.audience,
            subject=subject,
            claims={"iss": self.issuer_url},
        )

    async def aclose(self) -> None:
        """Close the lazily created JWKS HTTP client."""
        if self._http is not None:
            await self._http.aclose()
            self._http = None

    async def _load_jwks(self, *, force_refresh: bool = False) -> list[dict[str, Any]]:
        async with self._jwks_lock:
            now = time.monotonic()
            cache_valid = self._jwks and now - self._jwks_fetched_at < JWKS_CACHE_SECONDS
            refresh_throttled = (
                force_refresh
                and self._jwks
                and now - self._jwks_fetched_at < JWKS_REFRESH_COOLDOWN_SECONDS
            )
            if cache_valid and (not force_refresh or refresh_throttled):
                return self._jwks

            if self._http is None:
                self._http = httpx.AsyncClient(
                    timeout=httpx.Timeout(connect=5.0, read=5.0, write=5.0, pool=5.0),
                    follow_redirects=False,
                    headers={"Accept": "application/json"},
                )

            async with self._http.stream("GET", self._jwks_url) as response:
                response.raise_for_status()
                content_length = response.headers.get("Content-Length")
                if content_length and int(content_length) > MAX_JWKS_RESPONSE_BYTES:
                    raise ValueError("Auth0 JWKS response exceeds the configured size limit.")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(body) + len(chunk) > MAX_JWKS_RESPONSE_BYTES:
                        raise ValueError("Auth0 JWKS response exceeds the configured size limit.")
                    body.extend(chunk)

            payload = json.loads(body)
            keys = payload.get("keys") if isinstance(payload, dict) else None
            if not isinstance(keys, list) or not all(isinstance(item, dict) for item in keys):
                raise ValueError("Auth0 JWKS response has an invalid shape.")

            self._jwks = keys
            self._jwks_fetched_at = time.monotonic()
            return self._jwks

    @staticmethod
    def _find_jwk(jwks: list[dict[str, Any]], kid: str) -> dict[str, Any] | None:
        for jwk in jwks:
            if jwk.get("kid") == kid and jwk.get("kty") == "RSA" and jwk.get("use", "sig") == "sig":
                return jwk
        return None
