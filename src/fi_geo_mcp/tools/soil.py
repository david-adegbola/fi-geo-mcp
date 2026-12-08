"""Handler for query_soil_fi MCP tool (GTK superficial deposits map)."""

from __future__ import annotations

from collections import Counter

from fi_geo_mcp.clients.gtk import GtkClient
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.soil import QuerySoilInput, QuerySoilOutput
from fi_geo_mcp.tools._common import bbox_to_wgs84, parse_input


async def handle_query_soil_fi(
    payload: QuerySoilInput | dict,
    *,
    client: GtkClient,
) -> QuerySoilOutput | ToolErrorResponse:
    """Query GTK soil-type polygons within a Finland bbox."""
    req = parse_input(QuerySoilInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        polygons, truncated = await client.query_soil(
            bbox_wgs84=bbox_to_wgs84(req.bbox), scale=req.scale, limit=req.limit
        )
    except FiGeoError as exc:
        return exc.to_response()
    return QuerySoilOutput(
        scale=req.scale,
        count=len(polygons),
        truncated=truncated,
        peat_present=any(p.is_peat for p in polygons),
        class_counts=dict(Counter(p.surface_soil_class for p in polygons)),
        polygons=polygons,
    )
