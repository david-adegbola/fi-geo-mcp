"""Handler for query_geographic_names_fi MCP tool."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError

from fi_geo_mcp.clients.nls import NLSClient
from fi_geo_mcp.crs import assert_within_finland_bbox, transform_bbox
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.geographic_names import (
    GeographicNameFeature,
    QueryGeographicNamesInput,
    QueryGeographicNamesOutput,
)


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
    try:
        req = (
            payload
            if isinstance(payload, QueryGeographicNamesInput)
            else QueryGeographicNamesInput.model_validate(payload)
        )
    except ValidationError as exc:
        return ToolErrorResponse(error="INVALID_INPUT", message=exc.errors()[0]["msg"])

    active_secret = api_key_override or (secret_value if allow_env_fallback else None)
    try:
        bbox_wgs84: tuple[float, float, float, float] | None = None
        if req.bbox is not None:
            assert_within_finland_bbox(
                req.bbox.min_x,
                req.bbox.min_y,
                req.bbox.max_x,
                req.bbox.max_y,
                req.bbox.crs,
            )
            if req.bbox.crs == "EPSG:3067":
                bbox_wgs84 = transform_bbox(
                    req.bbox.min_x,
                    req.bbox.min_y,
                    req.bbox.max_x,
                    req.bbox.max_y,
                    "EPSG:3067",
                    "EPSG:4326",
                )
            else:
                bbox_wgs84 = (
                    req.bbox.min_x,
                    req.bbox.min_y,
                    req.bbox.max_x,
                    req.bbox.max_y,
                )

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
