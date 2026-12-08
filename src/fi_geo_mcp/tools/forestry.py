"""Handler for query_forest_stands_fi MCP tool (Metsakeskus)."""

from __future__ import annotations

from pydantic import ValidationError

from fi_geo_mcp.clients.metsakeskus import MetsakeskusClient
from fi_geo_mcp.crs import assert_within_finland_bbox, transform_bbox
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.forestry import (
    QueryForestStandsInput,
    QueryForestStandsOutput,
    QueryHarvestNoticesInput,
    QueryHarvestNoticesOutput,
    QueryKeyHabitatsInput,
    QueryKeyHabitatsOutput,
)
from fi_geo_mcp.tools._common import bbox_to_tm35fin, parse_input


async def handle_query_forest_stands_fi(
    payload: QueryForestStandsInput | dict,
    *,
    client: MetsakeskusClient,
) -> QueryForestStandsOutput | ToolErrorResponse:
    """Query Finnish Forest Centre (Metsakeskus) open forest stands within a Finland bbox."""
    try:
        req = (
            payload
            if isinstance(payload, QueryForestStandsInput)
            else QueryForestStandsInput.model_validate(payload)
        )
    except ValidationError as exc:
        return ToolErrorResponse(error="INVALID_INPUT", message=exc.errors()[0]["msg"])

    try:
        assert_within_finland_bbox(
            req.bbox.min_x, req.bbox.min_y, req.bbox.max_x, req.bbox.max_y, req.bbox.crs
        )
        if req.bbox.crs == "EPSG:4326":
            bbox_tm35fin = transform_bbox(
                req.bbox.min_x,
                req.bbox.min_y,
                req.bbox.max_x,
                req.bbox.max_y,
                "EPSG:4326",
                "EPSG:3067",
            )
        else:
            bbox_tm35fin = (req.bbox.min_x, req.bbox.min_y, req.bbox.max_x, req.bbox.max_y)

        stands, truncated = await client.query_forest_stands(
            bbox_tm35fin=bbox_tm35fin,
            limit=req.limit,
        )
        return QueryForestStandsOutput(count=len(stands), truncated=truncated, stands=stands)
    except FiGeoError as exc:
        return exc.to_response()


async def handle_query_harvest_notices_fi(
    payload: QueryHarvestNoticesInput | dict,
    *,
    client: MetsakeskusClient,
) -> QueryHarvestNoticesOutput | ToolErrorResponse:
    """Query Metsakeskus forest-use declarations (harvest notices) within a Finland bbox."""
    req = parse_input(QueryHarvestNoticesInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        notices, truncated = await client.query_harvest_notices(
            bbox_tm35fin=bbox_to_tm35fin(req.bbox),
            limit=req.limit,
            current_only=req.current_only,
        )
        return QueryHarvestNoticesOutput(count=len(notices), truncated=truncated, notices=notices)
    except FiGeoError as exc:
        return exc.to_response()


async def handle_query_key_habitats_fi(
    payload: QueryKeyHabitatsInput | dict,
    *,
    client: MetsakeskusClient,
) -> QueryKeyHabitatsOutput | ToolErrorResponse:
    """Query Metsakeskus valuable forest habitat patches within a Finland bbox."""
    req = parse_input(QueryKeyHabitatsInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        habitats, truncated = await client.query_key_habitats(
            bbox_tm35fin=bbox_to_tm35fin(req.bbox), limit=req.limit
        )
        return QueryKeyHabitatsOutput(count=len(habitats), truncated=truncated, habitats=habitats)
    except FiGeoError as exc:
        return exc.to_response()
