"""Handler for query_protected_areas_fi MCP tool (SYKE)."""

from __future__ import annotations

from pydantic import ValidationError

from fi_geo_mcp.clients.syke import SykeClient
from fi_geo_mcp.crs import assert_within_finland_bbox, transform_bbox
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.environment import QueryProtectedAreasInput, QueryProtectedAreasOutput


async def handle_query_protected_areas_fi(
    payload: QueryProtectedAreasInput | dict,
    *,
    client: SykeClient,
) -> QueryProtectedAreasOutput | ToolErrorResponse:
    """Query SYKE open Protected Sites / Natura 2000 areas within a Finland bbox."""
    try:
        req = (
            payload
            if isinstance(payload, QueryProtectedAreasInput)
            else QueryProtectedAreasInput.model_validate(payload)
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

        areas, truncated = await client.query_protected_areas(
            bbox_tm35fin=bbox_tm35fin,
            limit=req.limit,
        )
        return QueryProtectedAreasOutput(count=len(areas), truncated=truncated, areas=areas)
    except FiGeoError as exc:
        return exc.to_response()
