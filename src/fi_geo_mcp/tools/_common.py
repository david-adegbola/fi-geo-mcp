"""Shared input-handling helpers for MCP tool handlers."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from typing import Any

from pydantic import BaseModel, ValidationError

from fi_geo_mcp.crs import assert_within_finland_bbox, transform_bbox
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.common import BBoxInput


def parse_input[M: BaseModel](model: type[M], payload: M | dict[str, Any]) -> M | ToolErrorResponse:
    """Validate a raw payload against `model`, mapping the first error to INVALID_INPUT."""
    if isinstance(payload, model):
        return payload
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        return ToolErrorResponse(error="INVALID_INPUT", message=exc.errors()[0]["msg"])


def bbox_to_tm35fin(bbox: BBoxInput) -> tuple[float, float, float, float]:
    """Check a bbox lies in Finland and return it in EPSG:3067 (raises FiGeoError)."""
    assert_within_finland_bbox(bbox.min_x, bbox.min_y, bbox.max_x, bbox.max_y, bbox.crs)
    if bbox.crs == "EPSG:4326":
        return transform_bbox(
            bbox.min_x, bbox.min_y, bbox.max_x, bbox.max_y, "EPSG:4326", "EPSG:3067"
        )
    return (bbox.min_x, bbox.min_y, bbox.max_x, bbox.max_y)


def bbox_to_wgs84(bbox: BBoxInput) -> tuple[float, float, float, float]:
    """Check a bbox lies in Finland and return it in EPSG:4326 (raises FiGeoError)."""
    assert_within_finland_bbox(bbox.min_x, bbox.min_y, bbox.max_x, bbox.max_y, bbox.crs)
    if bbox.crs == "EPSG:3067":
        return transform_bbox(
            bbox.min_x, bbox.min_y, bbox.max_x, bbox.max_y, "EPSG:3067", "EPSG:4326"
        )
    return (bbox.min_x, bbox.min_y, bbox.max_x, bbox.max_y)


async def gather_layers(
    jobs: dict[str, Awaitable[Any]],
) -> tuple[dict[str, Any], dict[str, FiGeoError]]:
    """Run named layer queries concurrently; a failed layer is returned, not raised."""
    names = list(jobs)
    results = await asyncio.gather(*jobs.values(), return_exceptions=True)
    ok: dict[str, Any] = {}
    failed: dict[str, FiGeoError] = {}
    for name, result in zip(names, results, strict=True):
        if isinstance(result, FiGeoError):
            failed[name] = result
        elif isinstance(result, BaseException):
            raise result
        else:
            ok[name] = result
    return ok, failed


def layer_warnings(failed: dict[str, FiGeoError]) -> list[str]:
    return [f"{name}: {exc.code} - {exc.message}" for name, exc in failed.items()]
