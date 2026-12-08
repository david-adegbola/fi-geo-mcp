"""Handler for query_groundwater_flood_fi MCP tool (SYKE groundwater and flood hazard)."""

from __future__ import annotations

from collections.abc import Awaitable
from typing import Any

from fi_geo_mcp.clients.syke import FLOOD_RETURN_PERIODS, SykeClient
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.hydrology import (
    FloodType,
    QueryGroundwaterFloodInput,
    QueryGroundwaterFloodOutput,
)
from fi_geo_mcp.tools._common import (
    Assessment,
    gather_layers,
    layer_warnings,
    parse_input,
    search_area,
)

FLOOD_TYPES: tuple[FloodType, ...] = ("river", "sea")

FLOOD_UNMAPPED_NOTE = (
    "No {kind} flood hazard map covers this area, so {kind} flood exposure here is unknown "
    "(SYKE maps only selected areas)."
)


async def handle_query_groundwater_flood_fi(
    payload: QueryGroundwaterFloodInput | dict,
    *,
    client: SykeClient,
) -> QueryGroundwaterFloodOutput | ToolErrorResponse:
    """Query groundwater areas and flood hazard exposure within an area in Finland."""
    req = parse_input(QueryGroundwaterFloodInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        area = search_area(req)
    except FiGeoError as exc:
        return exc.to_response()
    themes = set(req.include or ("groundwater", "flood"))
    water = client.water
    jobs: dict[str, Awaitable[Any]] = {}
    if "groundwater" in themes:
        jobs["groundwater"] = water.groundwater_areas(area=area, limit=req.limit)
    if "flood" in themes:
        jobs["flood_risk_areas"] = water.flood_risk_areas(area=area)
        for flood_type in FLOOD_TYPES:
            jobs[f"flood_mapped_{flood_type}"] = water.flood_mapped(
                area=area, flood_type=flood_type
            )
            for period in FLOOD_RETURN_PERIODS:
                jobs[f"flood_{flood_type}_1_{period}a"] = water.flood_zone(
                    area=area, flood_type=flood_type, return_period=period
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
    flood_mapped: dict[str, str | None] = {
        t: ok[f"flood_mapped_{t}"] for t in FLOOD_TYPES if ok.get(f"flood_mapped_{t}")
    }
    flood_zones = [
        ok[f"flood_{t}_1_{p}a"]
        for t in FLOOD_TYPES
        for p in FLOOD_RETURN_PERIODS
        if f"flood_{t}_1_{p}a" in ok
    ]
    flood_risk_areas = ok.get("flood_risk_areas", [])

    notes: list[str] = []
    unmapped_types: list[str] = []
    if "flood" in themes:
        unmapped_types = [
            t for t in FLOOD_TYPES if f"flood_mapped_{t}" in ok and t not in flood_mapped
        ]
        notes.extend(FLOOD_UNMAPPED_NOTE.format(kind=t) for t in unmapped_types)
    found = len(groundwater) + sum(z.intersects for z in flood_zones) + len(flood_risk_areas)
    # Nothing found and no flood map here: the absence of flood zones says nothing.
    flood_unknown = "flood" in themes and len(unmapped_types) == len(FLOOD_TYPES)
    assessment = Assessment(
        area=area,
        found=found,
        truncated=gw_truncated,
        limit=req.limit,
        failed=warnings,
        not_mapped=flood_unknown and not found,
        notes=notes,
        none_found_note=(
            "No groundwater area and no mapped flood zone here."
            if "flood" in themes
            else "No classified groundwater area here."
        ),
    )
    return QueryGroundwaterFloodOutput(
        groundwater_areas=groundwater,
        groundwater_truncated=gw_truncated,
        flood_mapped=flood_mapped,
        flood_zones=flood_zones,
        flood_risk_areas=flood_risk_areas,
        warnings=warnings,
        **assessment.fields(),
    )
