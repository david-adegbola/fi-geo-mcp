"""Handler for query_heritage_sites_fi MCP tool (Finnish Heritage Agency)."""

from __future__ import annotations

from fi_geo_mcp.clients.museovirasto import MuseovirastoClient, buffer_zone_note
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.heritage import QueryHeritageSitesInput, QueryHeritageSitesOutput
from fi_geo_mcp.tools._common import Assessment, parse_input, search_area


async def handle_query_heritage_sites_fi(
    payload: QueryHeritageSitesInput | dict,
    *,
    client: MuseovirastoClient,
) -> QueryHeritageSitesOutput | ToolErrorResponse:
    """Query protected cultural heritage sites within an area in Finland."""
    req = parse_input(QueryHeritageSitesInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        area = search_area(req)
        result = await client.query_heritage_sites(
            area=area, limit=req.limit, categories=req.categories
        )
    except FiGeoError as exc:
        return exc.to_response()
    notes = []
    if result.truncated_categories:
        notes.append(
            "More sites exist in: "
            + ", ".join(result.truncated_categories)
            + ". Query those categories one at a time, or a smaller area, to list them all."
        )
    if buffer_note := buffer_zone_note(result.sites):
        notes.append(buffer_note)
    assessment = Assessment(
        area=area,
        found=len(result.sites),
        truncated=result.truncated,
        limit=req.limit,
        failed=result.warnings,
        notes=notes,
        none_found_note=(
            "No site is in the Heritage Agency register here. Unregistered remains can still "
            "turn up during ground works."
        ),
    )
    return QueryHeritageSitesOutput(
        count=len(result.sites),
        truncated=result.truncated,
        sites=result.sites,
        matched_by_category=result.matched_by_category,
        truncated_categories=result.truncated_categories,
        warnings=result.warnings,
        **assessment.fields(),
    )
