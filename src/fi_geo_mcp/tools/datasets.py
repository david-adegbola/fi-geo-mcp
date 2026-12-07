"""Handler for search_datasets_fi MCP tool (avoindata.suomi.fi catalogue)."""

from __future__ import annotations

from fi_geo_mcp.clients.avoindata import AvoindataClient
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.datasets import SearchDatasetsInput, SearchDatasetsOutput
from fi_geo_mcp.tools._common import parse_input


async def handle_search_datasets_fi(
    payload: SearchDatasetsInput | dict,
    *,
    client: AvoindataClient,
) -> SearchDatasetsOutput | ToolErrorResponse:
    """Search Finnish open dataset metadata. Never fetches dataset contents."""
    req = parse_input(SearchDatasetsInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        total, datasets = await client.search_datasets(
            query=req.query, limit=req.limit, lang=req.lang
        )
        return SearchDatasetsOutput(
            query=req.query, total_matches=total, count=len(datasets), datasets=datasets
        )
    except FiGeoError as exc:
        return exc.to_response()
