"""Handler for query_groundwater_flood_fi MCP tool (SYKE groundwater and flood hazard)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from typing import Any

from fi_geo_mcp.clients.syke import FLOOD_RETURN_PERIODS, SykeClient
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.hydrology import (
    FloodType,
    QueryGroundwaterFloodInput,
    QueryGroundwaterFloodOutput,
)
from fi_geo_mcp.tools._common import bbox_to_tm35fin, parse_input

FLOOD_TYPES: tuple[FloodType, ...] = ("river", "sea")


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


async def handle_query_groundwater_flood_fi(
    payload: QueryGroundwaterFloodInput | dict,
    *,
    client: SykeClient,
) -> QueryGroundwaterFloodOutput | ToolErrorResponse:
    """Query groundwater areas and flood hazard exposure within a Finland bbox."""
    req = parse_input(QueryGroundwaterFloodInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        bbox = bbox_to_tm35fin(req.bbox)
    except FiGeoError as exc:
        return exc.to_response()
    themes = set(req.include or ("groundwater", "flood"))
    water = client.water
    jobs: dict[str, Awaitable[Any]] = {}
    if "groundwater" in themes:
        jobs["groundwater"] = water.groundwater_areas(bbox_tm35fin=bbox, limit=req.limit)
    if "flood" in themes:
        jobs["flood_risk_areas"] = water.flood_risk_areas(bbox_tm35fin=bbox)
        for flood_type in FLOOD_TYPES:
            jobs[f"flood_mapped_{flood_type}"] = water.flood_mapped(
                bbox_tm35fin=bbox, flood_type=flood_type
            )
            for period in FLOOD_RETURN_PERIODS:
                jobs[f"flood_{flood_type}_1_{period}a"] = water.flood_zone(
                    bbox_tm35fin=bbox, flood_type=flood_type, return_period=period
                )
    ok, failed = await gather_layers(jobs)
    warnings = layer_warnings(failed)
    if not ok:
        first = next(iter(failed.values()))
        return ToolErrorResponse(
            error=first.code,
            message="All SYKE groundwater/flood layers failed: " + "; ".join(warnings),
        )
    groundwater, gw_truncated = ok.get("groundwater", ([], False))
    return QueryGroundwaterFloodOutput(
        groundwater_areas=groundwater,
        groundwater_truncated=gw_truncated,
        flood_mapped={
            t: ok[f"flood_mapped_{t}"] for t in FLOOD_TYPES if ok.get(f"flood_mapped_{t}")
        },
        flood_zones=[
            ok[f"flood_{t}_1_{p}a"]
            for t in FLOOD_TYPES
            for p in FLOOD_RETURN_PERIODS
            if f"flood_{t}_1_{p}a" in ok
        ],
        flood_risk_areas=ok.get("flood_risk_areas", []),
        warnings=warnings,
    )
