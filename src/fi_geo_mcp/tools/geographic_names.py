"""Handler for query_geographic_names_fi MCP tool."""

from __future__ import annotations

from typing import Any

from fi_geo_mcp.clients.nls import NLSClient
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.geographic_names import (
    GeographicNameFeature,
    QueryGeographicNamesInput,
    QueryGeographicNamesOutput,
)
from fi_geo_mcp.tools._common import bbox_to_wgs84, parse_input


def _build_compact_geojson(features: list[GeographicNameFeature]) -> dict[str, Any]:
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "id": feat.place_id,
                "geometry": {
                    "type": "Point",
                    "coordinates": [feat.coordinates.wgs84.lon, feat.coordinates.wgs84.lat],
                },
                "properties": {
                    "names": [n.spelling for n in feat.names],
                    "place_type": feat.place_type,
                    "municipality": feat.municipality,
                },
            }
            for feat in features
        ],
    }


async def handle_query_geographic_names_fi(
    payload: QueryGeographicNamesInput | dict,
    *,
    client: NLSClient,
    secret_value: str | None = None,
    api_key_override: str | None = None,
    allow_env_fallback: bool = True,
) -> QueryGeographicNamesOutput | ToolErrorResponse:
    """Query NLS Geographic Names OGC API Features v1 with strict bounds and result caps."""
    req = parse_input(QueryGeographicNamesInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req

    active_secret = api_key_override or (secret_value if allow_env_fallback else None)
    try:
        bbox_wgs84 = bbox_to_wgs84(req.bbox) if req.bbox is not None else None

        features, truncated = await client.query_geographic_names(
            name=req.name,
            bbox_wgs84=bbox_wgs84,
            place_type=req.place_type,
            limit=req.limit,
            api_key_override=api_key_override,
            allow_env_fallback=allow_env_fallback,
        )
        geojson = _build_compact_geojson(features) if req.include_geojson else None
        return QueryGeographicNamesOutput(
            count=len(features),
            truncated=truncated,
            features=features,
            geojson=geojson,
        )
    except FiGeoError as exc:
        return exc.to_response(active_secret)
