"""Handler for query_soil_fi MCP tool (GTK superficial deposits map)."""

from __future__ import annotations

from collections import Counter

from fi_geo_mcp.clients.gtk import GtkClient
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.soil import QuerySoilInput, QuerySoilOutput
from fi_geo_mcp.tools._common import Assessment, parse_input, search_area

UNMAPPED_NOTE = (
    "{n} of {total} returned polygons are unmapped (kartoittamaton), typically built-up "
    "land: GTK records no soil type there, so they say nothing about the soil."
)


async def handle_query_soil_fi(
    payload: QuerySoilInput | dict,
    *,
    client: GtkClient,
) -> QuerySoilOutput | ToolErrorResponse:
    """Query GTK soil-type polygons within an area in Finland."""
    req = parse_input(QuerySoilInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        area = search_area(req)
        polygons, truncated = await client.query_soil(area=area, scale=req.scale, limit=req.limit)
    except FiGeoError as exc:
        return exc.to_response()
    counts: Counter[str] = Counter(p.surface_soil_class for p in polygons)
    unmapped = counts.get("unmapped", 0)
    all_unmapped = bool(polygons) and unmapped == len(polygons)
    no_20k_coverage = req.scale == "20k" and not polygons
    notes = []
    if unmapped:
        notes.append(UNMAPPED_NOTE.format(n=unmapped, total=len(polygons)))
    if no_20k_coverage:
        notes.append(
            "The 1:20 000 map does not cover this area (it is not nationwide). Try scale='200k'."
        )
    assessment = Assessment(
        area=area,
        found=len(polygons) - unmapped,
        truncated=truncated,
        limit=req.limit,
        not_mapped=all_unmapped or no_20k_coverage,
        notes=notes,
        none_found_note="GTK returned no soil polygons for this area.",
    )
    return QuerySoilOutput(
        scale=req.scale,
        count=len(polygons),
        truncated=truncated,
        peat_present=any(p.is_peat for p in polygons),
        class_counts=dict(counts),
        polygons=polygons,
        **assessment.fields(),
    )
