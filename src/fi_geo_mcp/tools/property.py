"""Handler for lookup_property_fi (NLS open cadastral parcels)."""

from __future__ import annotations

import re
from typing import Any

from shapely.geometry import Point, mapping, shape
from shapely.geometry.base import BaseGeometry

from fi_geo_mcp.clients.nls import NLSClient
from fi_geo_mcp.crs import assert_within_finland_point, to_dual_coordinate, transform_point
from fi_geo_mcp.errors import FiGeoError, InvalidInputError, ToolErrorResponse
from fi_geo_mcp.schemas.property import LookupPropertyInput, LookupPropertyOutput, Parcel
from fi_geo_mcp.tools._common import parse_input
from fi_geo_mcp.tools.geoprocessing import geometry_in_crs

_HYPHENATED = re.compile(r"^(\d{1,3})-(\d{1,3})-(\d{1,4})-(\d{1,4})$")
_DIGITS = re.compile(r"^\d{14}$")
POINT_SEARCH_M = 1.0


def normalise_property_id(raw: str) -> str:
    """Return the 14-digit form of a property ID given hyphenated or as 14 digits."""
    value = raw.strip().replace(" ", "")
    if _DIGITS.fullmatch(value):
        return value
    match = _HYPHENATED.fullmatch(value)
    if not match:
        raise InvalidInputError(
            "property_id must look like '49-452-2-1321' (municipality-village-group-unit) "
            "or 14 digits like '04945200021321'."
        )
    municipality, village, group, unit = match.groups()
    return f"{municipality:0>3}{village:0>3}{group:0>4}{unit:0>4}"


def display_property_id(pid: str) -> str:
    return "-".join(str(int(part)) for part in (pid[0:3], pid[3:6], pid[6:10], pid[10:14]))


def _feature_geometry(feature: dict[str, Any]) -> BaseGeometry | None:
    geometry = feature.get("geometry")
    if not isinstance(geometry, dict):
        return None
    try:
        geom = shape(geometry)
    except (ValueError, TypeError, AttributeError):
        return None
    return None if geom.is_empty else geom


def _feature_pid(feature: dict[str, Any]) -> str | None:
    props = feature.get("properties")
    pid = props.get("kiinteistotunnus") if isinstance(props, dict) else None
    return pid if isinstance(pid, str) and _DIGITS.fullmatch(pid) else None


async def handle_lookup_property_fi(
    payload: LookupPropertyInput | dict,
    *,
    client: NLSClient,
    secret_value: str | None = None,
    api_key_override: str | None = None,
    allow_env_fallback: bool = True,
) -> LookupPropertyOutput | ToolErrorResponse:
    """Find a property's parcels by property ID, or the property at a point."""
    req = parse_input(LookupPropertyInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    active_secret = api_key_override or (secret_value if allow_env_fallback else None)
    notes: list[str] = []
    query_point: Point | None = None
    query_coordinates = None
    try:
        if req.property_id is not None:
            pid = normalise_property_id(req.property_id)
        else:
            x, y = float(req.x or 0.0), float(req.y or 0.0)  # both set: model validator
            assert_within_finland_point(x, y, req.crs)
            easting, northing = transform_point(x, y, req.crs, "EPSG:3067")
            query_point = Point(easting, northing)
            query_coordinates = to_dual_coordinate(x, y, req.crs)
            nearby, _, register_date = await client.property_parcels(
                bbox_tm35fin=(
                    easting - POINT_SEARCH_M,
                    northing - POINT_SEARCH_M,
                    easting + POINT_SEARCH_M,
                    northing + POINT_SEARCH_M,
                ),
                limit=10,
                api_key_override=api_key_override,
                allow_env_fallback=allow_env_fallback,
            )
            hits = [
                f
                for f in nearby
                if (g := _feature_geometry(f)) is not None and g.covers(query_point)
            ]
            found_pid = _feature_pid(hits[0]) if hits else None
            if found_pid is None:
                return LookupPropertyOutput(
                    found=False,
                    query_coordinates=query_coordinates,
                    register_date=register_date,
                    notes=["No registered parcel contains this point."],
                )
            pid = found_pid
        features, truncated, register_date = await client.property_parcels(
            property_id=pid,
            limit=req.limit,
            api_key_override=api_key_override,
            allow_env_fallback=allow_env_fallback,
        )
    except FiGeoError as exc:
        return exc.to_response(active_secret)

    parcels: list[Parcel] = []
    for feature in features:
        geom = _feature_geometry(feature)
        if geom is None or _feature_pid(feature) != pid:
            continue
        centroid = geom.centroid
        if not geom.covers(centroid):  # e.g. a crescent-shaped parcel
            centroid = geom.representative_point()
        parcels.append(
            Parcel(
                area_ha=round(geom.area / 10_000, 4),
                centroid=to_dual_coordinate(centroid.x, centroid.y, "EPSG:3067"),
                contains_query_point=geom.covers(query_point) if query_point else None,
                geometry=dict(mapping(geometry_in_crs(geom, "EPSG:4326")))
                if req.include_geometry
                else None,
            )
        )
    if not parcels:
        return LookupPropertyOutput(
            found=False,
            property_id=pid,
            property_id_display=display_property_id(pid),
            query_coordinates=query_coordinates,
            register_date=register_date,
            notes=["No parcels found for this property ID in the open cadastral data."],
        )
    if truncated:
        notes.append(f"The property has more than {req.limit} parcels; raise limit to see more.")
    notes.append(
        "Open cadastral data has parcel boundaries and IDs only, no owner or valuation data. "
        "Boundaries are for reference, not legally binding surveys."
    )
    return LookupPropertyOutput(
        found=True,
        property_id=pid,
        property_id_display=display_property_id(pid),
        municipality_code=pid[:3],
        query_coordinates=query_coordinates,
        parcel_count=len(parcels),
        total_area_ha=round(sum(p.area_ha for p in parcels), 4),
        truncated=truncated,
        parcels=parcels,
        register_date=register_date,
        notes=notes,
    )
