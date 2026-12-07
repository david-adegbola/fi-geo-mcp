"""Base async HTTP client with timeouts, redirect safety, and structured error mapping."""

from __future__ import annotations

import logging
import time
from typing import Any

import httpx

from fi_geo_mcp import __version__
from fi_geo_mcp.errors import (
    UpstreamAuthError,
    UpstreamHttpError,
    UpstreamParseError,
    UpstreamRateLimitError,
    UpstreamTimeoutError,
    redact_secrets,
)

logger = logging.getLogger("fi_geo_mcp.clients")


def build_async_http_client(timeout_seconds: float = 15.0) -> httpx.AsyncClient:
    """Create a hardened shared httpx.AsyncClient for upstream spatial APIs."""
    return httpx.AsyncClient(
        timeout=httpx.Timeout(
            connect=5.0,
            read=timeout_seconds,
            write=5.0,
            pool=5.0,
        ),
        follow_redirects=False,
        headers={
            "User-Agent": f"fi-geo-mcp/{__version__}",
            "Accept": "application/geo+json, application/json",
        },
    )


def _parse_retry_after(header_value: str | None) -> int | None:
    if not header_value:
        return None
    stripped = header_value.strip()
    if stripped.isdigit():
        return int(stripped)
    return None


class BaseSpatialClient:
    """Reusable base class for NLS (v1), Metsakeskus (v2), and SYKE (v2) clients."""

    def __init__(
        self,
        *,
        http_client: httpx.AsyncClient,
        base_url: str,
        secret_value: str | None = None,
    ) -> None:
        self._http = http_client
        self._base_url = base_url.rstrip("/")
        self._secret_value = secret_value

    async def _get_json(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        auth: httpx.Auth | None = None,
        operation: str = "upstream_get",
    ) -> dict[str, Any]:
        url = f"{self._base_url}{path}"
        start = time.monotonic()
        try:
            response = await self._http.get(url, params=params, auth=auth)
        except httpx.TimeoutException as exc:
            elapsed_ms = int((time.monotonic() - start) * 1000)
            logger.warning("operation=%s status=timeout elapsed_ms=%d", operation, elapsed_ms)
            raise UpstreamTimeoutError(
                f"Upstream spatial API timed out during {operation}. "
                "Try narrowing your bounding box or reducing limit.",
                details={"operation": operation},
            ) from exc
        except httpx.HTTPError as exc:
            elapsed_ms = int((time.monotonic() - start) * 1000)
            logger.warning("operation=%s status=http_error elapsed_ms=%d", operation, elapsed_ms)
            safe_msg = redact_secrets(str(exc), self._secret_value)
            raise UpstreamHttpError(
                f"Network error contacting upstream API during {operation}: {safe_msg}",
                details={"operation": operation},
            ) from exc

        elapsed_ms = int((time.monotonic() - start) * 1000)
        status = response.status_code
        logger.info("operation=%s status=%d elapsed_ms=%d", operation, status, elapsed_ms)

        if status in (401, 403):
            raise UpstreamAuthError(
                "Upstream API rejected authentication (HTTP 401/403). "
                "Verify that NLS_API_KEY is valid and active in NLS OmaTili.",
                details={"upstream_status": status},
            )

        if status == 429:
            retry_after = _parse_retry_after(response.headers.get("Retry-After"))
            raise UpstreamRateLimitError(
                "Upstream API rate limit exceeded (HTTP 429). Wait before retrying.",
                details={
                    "upstream_status": status,
                    "retry_after_seconds": retry_after,
                },
            )

        if status < 200 or status >= 300:
            raise UpstreamHttpError(
                f"Upstream spatial API returned HTTP {status} during {operation}.",
                details={"upstream_status": status, "operation": operation},
            )

        try:
            payload = response.json()
        except ValueError as exc:
            raise UpstreamParseError(
                f"Upstream API returned invalid JSON during {operation}.",
                details={"upstream_status": status, "operation": operation},
            ) from exc

        if not isinstance(payload, dict):
            raise UpstreamParseError(
                f"Upstream API returned unexpected JSON root type during {operation}.",
                details={"upstream_status": status, "operation": operation},
            )
        return payload
