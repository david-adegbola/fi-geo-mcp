"""Handler for query_heritage_sites_fi MCP tool (Finnish Heritage Agency)."""

from __future__ import annotations

from fi_geo_mcp.clients.museovirasto import MuseovirastoClient
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.heritage import QueryHeritageSitesInput, QueryHeritageSitesOutput
from fi_geo_mcp.tools._common import bbox_to_tm35fin, parse_input


async def handle_query_heritage_sites_fi(
    payload: QueryHeritageSitesInput | dict,
    *,
    client: MuseovirastoClient,
) -> QueryHeritageSitesOutput | ToolErrorResponse:
    """Query protected cultural heritage sites within a Finland bbox."""
    req = parse_input(QueryHeritageSitesInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        sites, truncated, warnings = await client.query_heritage_sites(
            bbox_tm35fin=bbox_to_tm35fin(req.bbox),
            limit=req.limit,
            categories=req.categories,
        )
        return QueryHeritageSitesOutput(
            count=len(sites), truncated=truncated, sites=sites, warnings=warnings
        )
    except FiGeoError as exc:
        return exc.to_response()
