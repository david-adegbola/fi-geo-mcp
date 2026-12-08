"""Handler for query_protected_areas_fi MCP tool (SYKE)."""

from __future__ import annotations

from fi_geo_mcp.clients.syke import SykeClient
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.environment import QueryProtectedAreasInput, QueryProtectedAreasOutput
from fi_geo_mcp.tools._common import Assessment, parse_input, search_area


async def handle_query_protected_areas_fi(
    payload: QueryProtectedAreasInput | dict,
    *,
    client: SykeClient,
) -> QueryProtectedAreasOutput | ToolErrorResponse:
    """Query SYKE open Protected Sites / Natura 2000 areas within an area in Finland."""
    req = parse_input(QueryProtectedAreasInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        area = search_area(req)
        areas, truncated = await client.query_protected_areas(area=area, limit=req.limit)
    except FiGeoError as exc:
        return exc.to_response()
    assessment = Assessment(
        area=area,
        found=len(areas),
        truncated=truncated,
        limit=req.limit,
        none_found_note=(
            "No Natura 2000 site or nature conservation area is recorded here. Protection "
            "through land-use plans or the Forest Act is not covered by these layers."
        ),
    )
    return QueryProtectedAreasOutput(
        count=len(areas), truncated=truncated, areas=areas, **assessment.fields()
    )
