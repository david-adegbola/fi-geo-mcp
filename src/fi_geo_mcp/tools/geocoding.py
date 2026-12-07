"""Handlers for geocode_place_fi and reverse_geocode_fi MCP tools."""

from __future__ import annotations

from pydantic import ValidationError

from fi_geo_mcp.clients.nls import NLSClient
from fi_geo_mcp.crs import (
    assert_within_finland_bbox,
    assert_within_finland_point,
    to_dual_coordinate,
    transform_bbox,
)
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.geocoding import (
    GeocodeMatch,
    GeocodePlaceInput,
    GeocodePlaceOutput,
    ReverseGeocodeInput,
    ReverseGeocodeOutput,
)


async def handle_geocode_place_fi(
    payload: GeocodePlaceInput | dict,
    *,
    client: NLSClient,
    secret_value: str | None = None,
    api_key_override: str | None = None,
    allow_env_fallback: bool = True,
) -> GeocodePlaceOutput | ToolErrorResponse:
    """Search Finnish place names, addresses, or cadastral IDs via NLS Geocoding API v2."""
    try:
        req = (
            payload
            if isinstance(payload, GeocodePlaceInput)
            else GeocodePlaceInput.model_validate(payload)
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

        near_wgs84: tuple[float, float] | None = None
        if req.near is not None:
            assert_within_finland_point(req.near.lon, req.near.lat, "EPSG:4326")
            near_wgs84 = (req.near.lon, req.near.lat)

        has_context = req.region is not None or bbox_wgs84 is not None or near_wgs84 is not None
        candidates = await client.geocode_search(
            query=req.query,
            limit=25 if has_context else max(req.limit, 5),
            lang=req.lang,
            sources=req.sources,
            region=req.region,
            bbox_wgs84=bbox_wgs84,
            near_wgs84=near_wgs84,
            api_key_override=api_key_override,
            allow_env_fallback=allow_env_fallback,
        )
        normalized_query = req.query.strip().casefold()
        candidates = sorted(
            candidates,
            key=lambda match: match.name.strip().casefold() != normalized_query,
        )
        matches = candidates[: req.limit]
        return GeocodePlaceOutput(
            query=req.query,
            count=len(matches),
            results=matches,
            ambiguous=_has_ambiguous_exact_matches(req.query, candidates),
        )
    except FiGeoError as exc:
        return exc.to_response(active_secret)


def _has_ambiguous_exact_matches(query: str, candidates: list[GeocodeMatch]) -> bool:
    normalized_query = query.strip().casefold()
    locations = {
        (match.coordinates.wgs84.lon, match.coordinates.wgs84.lat)
        for match in candidates
        if match.name.strip().casefold() == normalized_query
    }
    return len(locations) > 1


async def handle_reverse_geocode_fi(
    payload: ReverseGeocodeInput | dict,
    *,
    client: NLSClient,
    secret_value: str | None = None,
    api_key_override: str | None = None,
    allow_env_fallback: bool = True,
) -> ReverseGeocodeOutput | ToolErrorResponse:
    """Look up nearest Finnish place/address for WGS84 or ETRS-TM35FIN coordinates."""
    try:
        req = (
            payload
            if isinstance(payload, ReverseGeocodeInput)
            else ReverseGeocodeInput.model_validate(payload)
        )
    except ValidationError as exc:
        return ToolErrorResponse(error="INVALID_INPUT", message=exc.errors()[0]["msg"])

    active_secret = api_key_override or (secret_value if allow_env_fallback else None)
    try:
        assert_within_finland_point(req.x, req.y, req.crs)
        query_coords = to_dual_coordinate(req.x, req.y, req.crs)
        matches = await client.reverse_geocode(
            lon=query_coords.wgs84.lon,
            lat=query_coords.wgs84.lat,
            radius_km=req.radius_km,
            limit=req.limit,
            lang=req.lang,
            sources=req.sources,
            api_key_override=api_key_override,
            allow_env_fallback=allow_env_fallback,
        )
        return ReverseGeocodeOutput(
            query_coordinates=query_coords,
            count=len(matches),
            results=matches,
        )
    except FiGeoError as exc:
        return exc.to_response(active_secret)
