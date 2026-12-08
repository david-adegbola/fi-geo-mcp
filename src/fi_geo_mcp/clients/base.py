"""Base async HTTP client with timeouts, redirect safety, and structured error mapping."""

from __future__ import annotations

import json
import logging
import math
import time
from typing import Any

import httpx

from fi_geo_mcp import __version__
from fi_geo_mcp.crs import to_dual_coordinate
from fi_geo_mcp.errors import (
    UpstreamAuthError,
    UpstreamHttpError,
    UpstreamParseError,
    UpstreamRateLimitError,
    UpstreamResponseTooLargeError,
    UpstreamTimeoutError,
    redact_secrets,
)
from fi_geo_mcp.provenance import record_request
from fi_geo_mcp.schemas.common import DualCoordinate, SupportedCRS

logger = logging.getLogger("fi_geo_mcp.clients")
MAX_UPSTREAM_RESPONSE_BYTES = 8 * 1024 * 1024

# Query parameters as httpx accepts them: a mapping, or (name, value) pairs for repeated keys.
QueryPairs = list[tuple[str, str | int | float | bool | None]]


def extract_geometry_centroid(
    geometry: dict[str, Any] | None, *, crs: SupportedCRS = "EPSG:3067"
) -> DualCoordinate | None:
    """Compute a planar centroid from Point/Polygon/MultiPolygon GeoJSON.

    MultiPoint/LineString/MultiLineString fall back to the mean of their vertices.
    """
    if not isinstance(geometry, dict):
        return None
    gtype = geometry.get("type")
    coords = geometry.get("coordinates")
    if not isinstance(coords, list) or not coords:
        return None

    if gtype == "Point":
        point = _finite_xy(coords)
        return to_dual_coordinate(point[0], point[1], crs) if point is not None else None
    if gtype == "Polygon":
        polygons = [coords]
    elif gtype == "MultiPolygon":
        polygons = coords
    elif gtype in ("MultiPoint", "LineString", "MultiLineString"):
        vertices = coords if gtype != "MultiLineString" else [p for line in coords for p in line]
        points = [_finite_xy(v) for v in vertices if isinstance(v, list)]
        if not points or any(p is None for p in points):
            return None
        xs = [p[0] for p in points if p is not None]
        ys = [p[1] for p in points if p is not None]
        return to_dual_coordinate(sum(xs) / len(xs), sum(ys) / len(ys), crs)
    else:
        return None

    weighted_x = 0.0
    weighted_y = 0.0
    total_area = 0.0
    for polygon in polygons:
        if not isinstance(polygon, list) or not polygon:
            return None
        rings = [_ring_centroid(ring) for ring in polygon]
        if not rings or rings[0] is None:
            return None

        exterior_x, exterior_y, exterior_area = rings[0]
        polygon_area = exterior_area
        polygon_x = exterior_x * exterior_area
        polygon_y = exterior_y * exterior_area
        for hole in rings[1:]:
            if hole is None:
                return None
            hole_x, hole_y, hole_area = hole
            polygon_area -= hole_area
            polygon_x -= hole_x * hole_area
            polygon_y -= hole_y * hole_area
        if polygon_area <= 0:
            return None
        weighted_x += polygon_x
        weighted_y += polygon_y
        total_area += polygon_area

    if total_area <= 0:
        return None
    return to_dual_coordinate(weighted_x / total_area, weighted_y / total_area, crs)


def _ring_centroid(ring: Any) -> tuple[float, float, float] | None:
    if not isinstance(ring, list):
        return None
    points = []
    for point in ring:
        xy = _finite_xy(point)
        if xy is None:
            return None
        points.append(xy)
    if len(points) > 1 and points[0] == points[-1]:
        points.pop()
    if len(points) < 3:
        return None

    area_twice = 0.0
    centroid_x_numerator = 0.0
    centroid_y_numerator = 0.0
    for index, (x1, y1) in enumerate(points):
        x2, y2 = points[(index + 1) % len(points)]
        cross = x1 * y2 - x2 * y1
        area_twice += cross
        centroid_x_numerator += (x1 + x2) * cross
        centroid_y_numerator += (y1 + y2) * cross
    if math.isclose(area_twice, 0.0):
        return None

    centroid_x = centroid_x_numerator / (3.0 * area_twice)
    centroid_y = centroid_y_numerator / (3.0 * area_twice)
    return centroid_x, centroid_y, abs(area_twice) / 2.0


def _finite_xy(coords: Any) -> tuple[float, float] | None:
    if (
        not isinstance(coords, list)
        or len(coords) < 2
        or not isinstance(coords[0], (int, float))
        or isinstance(coords[0], bool)
        or not isinstance(coords[1], (int, float))
        or isinstance(coords[1], bool)
    ):
        return None
    try:
        x, y = float(coords[0]), float(coords[1])
    except OverflowError:
        return None
    return (x, y) if math.isfinite(x) and math.isfinite(y) else None


def build_async_http_client(timeout_seconds: float = 15.0) -> httpx.AsyncClient:
    """Create a hardened shared httpx.AsyncClient for upstream spatial APIs."""
    return httpx.AsyncClient(
        timeout=httpx.Timeout(
            connect=5.0,
            read=timeout_seconds,
            write=5.0,
            pool=5.0,
        ),
        limits=httpx.Limits(max_connections=12, max_keepalive_connections=8),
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


_DEFAULT_AUTH_HINT = "Verify that NLS_API_KEY is valid and active in NLS OmaTili."


class BaseSpatialClient:
    """Reusable base class for NLS, Metsakeskus, and SYKE spatial API clients."""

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
        secret_value_override: str | None = None,
    ) -> dict[str, Any]:
        body, status = await self._get_bytes(
            path,
            params=params,
            auth=auth,
            operation=operation,
            secret_value_override=secret_value_override,
        )
        try:
            payload = json.loads(body)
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

    async def _get_bytes(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        auth: httpx.Auth | None = None,
        operation: str = "upstream_get",
        secret_value_override: str | None = None,
    ) -> tuple[bytes, int]:
        """GET a 2xx upstream body (size-capped) and return it with the HTTP status."""
        return await self._request_bytes(
            "GET",
            f"{self._base_url}{path}",
            params=params,
            auth=auth,
            operation=operation,
            secret_value_override=secret_value_override,
        )

    async def _post_json(
        self,
        url: str,
        *,
        json_body: dict[str, Any] | None = None,
        form: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        operation: str = "upstream_post",
        secret_value_override: str | None = None,
        auth_hint: str = _DEFAULT_AUTH_HINT,
    ) -> dict[str, Any]:
        """POST JSON or form data to an absolute URL and return the JSON object response."""
        body, status = await self._request_bytes(
            "POST",
            url,
            json_body=json_body,
            form=form,
            headers=headers,
            operation=operation,
            secret_value_override=secret_value_override,
            auth_hint=auth_hint,
        )
        try:
            payload = json.loads(body)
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

    async def _request_bytes(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | QueryPairs | None = None,
        json_body: dict[str, Any] | None = None,
        form: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        auth: httpx.Auth | None = None,
        operation: str = "upstream_get",
        secret_value_override: str | None = None,
        auth_hint: str = _DEFAULT_AUTH_HINT,
    ) -> tuple[bytes, int]:
        """Send a request and return a 2xx body (size-capped) with the HTTP status."""
        active_secret = secret_value_override or self._secret_value
        start = time.monotonic()
        try:
            async with self._http.stream(
                method, url, params=params, json=json_body, data=form, headers=headers, auth=auth
            ) as response:
                status = response.status_code
                record_request(
                    operation=operation,
                    method=method,
                    url=redact_secrets(str(response.request.url), active_secret),
                    status=status,
                )

                if status in (401, 403):
                    raise UpstreamAuthError(
                        f"Upstream API rejected authentication (HTTP 401/403). {auth_hint}",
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

                content_length = response.headers.get("Content-Length")
                if content_length:
                    try:
                        if int(content_length) > MAX_UPSTREAM_RESPONSE_BYTES:
                            raise UpstreamResponseTooLargeError(
                                f"Upstream response exceeded the "
                                f"{MAX_UPSTREAM_RESPONSE_BYTES}-byte limit during {operation}. "
                                "Try narrowing your bounding box or reducing limit.",
                                details={
                                    "operation": operation,
                                    "max_bytes": MAX_UPSTREAM_RESPONSE_BYTES,
                                },
                            )
                    except ValueError:
                        pass

                body = bytearray()
                async for chunk in response.aiter_bytes():
                    if len(body) + len(chunk) > MAX_UPSTREAM_RESPONSE_BYTES:
                        raise UpstreamResponseTooLargeError(
                            f"Upstream response exceeded the "
                            f"{MAX_UPSTREAM_RESPONSE_BYTES}-byte limit during {operation}. "
                            "Try narrowing your bounding box or reducing limit.",
                            details={
                                "operation": operation,
                                "max_bytes": MAX_UPSTREAM_RESPONSE_BYTES,
                            },
                        )
                    body.extend(chunk)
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
            safe_msg = redact_secrets(str(exc), active_secret)
            raise UpstreamHttpError(
                f"Network error contacting upstream API during {operation}: {safe_msg}",
                details={"operation": operation},
            ) from exc

        elapsed_ms = int((time.monotonic() - start) * 1000)
        logger.info("operation=%s status=%d elapsed_ms=%d", operation, status, elapsed_ms)
        return bytes(body), status
