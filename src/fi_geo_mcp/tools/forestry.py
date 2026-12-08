"""Handlers for the Metsakeskus forest tools: stands, harvest notices, key habitats."""

from __future__ import annotations

from fi_geo_mcp.clients.metsakeskus import MetsakeskusClient
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.forestry import (
    QueryForestStandsInput,
    QueryForestStandsOutput,
    QueryHarvestNoticesInput,
    QueryHarvestNoticesOutput,
    QueryKeyHabitatsInput,
    QueryKeyHabitatsOutput,
)
from fi_geo_mcp.tools._common import Assessment, parse_input, search_area

PRIVATE_FOREST_NOTE = (
    "Metsakeskus open forest data covers privately owned forest; state-owned forest is not "
    "included."
)


async def handle_query_forest_stands_fi(
    payload: QueryForestStandsInput | dict,
    *,
    client: MetsakeskusClient,
) -> QueryForestStandsOutput | ToolErrorResponse:
    """Query Finnish Forest Centre (Metsakeskus) open forest stands within an area."""
    req = parse_input(QueryForestStandsInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        area = search_area(req)
        stands, truncated = await client.query_forest_stands(area=area, limit=req.limit)
    except FiGeoError as exc:
        return exc.to_response()
    assessment = Assessment(
        area=area,
        found=len(stands),
        truncated=truncated,
        limit=req.limit,
        notes=[PRIVATE_FOREST_NOTE],
        none_found_note=(
            "No stands here does not mean no forest: the area may be state-owned forest, "
            "built-up land, water or not yet surveyed."
        ),
    )
    return QueryForestStandsOutput(
        count=len(stands), truncated=truncated, stands=stands, **assessment.fields()
    )


async def handle_query_harvest_notices_fi(
    payload: QueryHarvestNoticesInput | dict,
    *,
    client: MetsakeskusClient,
) -> QueryHarvestNoticesOutput | ToolErrorResponse:
    """Query Metsakeskus forest-use declarations (harvest notices) within an area."""
    req = parse_input(QueryHarvestNoticesInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        area = search_area(req)
        notices, truncated = await client.query_harvest_notices(
            area=area, limit=req.limit, current_only=req.current_only
        )
    except FiGeoError as exc:
        return exc.to_response()
    scope = "in force" if req.current_only else "on record"
    assessment = Assessment(
        area=area,
        found=len(notices),
        truncated=truncated,
        limit=req.limit,
        notes=[
            "A notice declares an intention to cut within its validity period; it does not "
            "show that cutting has happened."
        ],
        none_found_note=(
            f"No forest-use declarations {scope} here in Metsakeskus data. Small cuts that "
            "need no declaration would not appear."
        ),
    )
    return QueryHarvestNoticesOutput(
        count=len(notices), truncated=truncated, notices=notices, **assessment.fields()
    )


async def handle_query_key_habitats_fi(
    payload: QueryKeyHabitatsInput | dict,
    *,
    client: MetsakeskusClient,
) -> QueryKeyHabitatsOutput | ToolErrorResponse:
    """Query Metsakeskus valuable forest habitat patches within an area."""
    req = parse_input(QueryKeyHabitatsInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        area = search_area(req)
        habitats, truncated = await client.query_key_habitats(area=area, limit=req.limit)
    except FiGeoError as exc:
        return exc.to_response()
    assessment = Assessment(
        area=area,
        found=len(habitats),
        truncated=truncated,
        limit=req.limit,
        notes=[PRIVATE_FOREST_NOTE],
        none_found_note=(
            "No habitat patches are recorded here. Unrecorded valuable habitats can still "
            "exist; this is not a field survey."
        ),
    )
    return QueryKeyHabitatsOutput(
        count=len(habitats), truncated=truncated, habitats=habitats, **assessment.fields()
    )
