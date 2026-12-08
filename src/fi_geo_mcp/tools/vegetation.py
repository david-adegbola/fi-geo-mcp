"""Handler for get_vegetation_index_fi (Copernicus Sentinel-2 NDVI statistics)."""

from __future__ import annotations

import datetime as dt

from shapely.geometry import mapping

from fi_geo_mcp.clients.copernicus import CopernicusClient
from fi_geo_mcp.errors import FiGeoError, MissingApiKeyError, ToolErrorResponse
from fi_geo_mcp.schemas.vegetation import (
    MAX_NDVI_AREA_KM2,
    MAX_NDVI_DAYS,
    GetVegetationIndexInput,
    GetVegetationIndexOutput,
)
from fi_geo_mcp.tools._common import parse_input
from fi_geo_mcp.tools.geoprocessing import parse_geometry_metric

MAX_AREA_VERTICES = 1000


async def handle_get_vegetation_index_fi(
    payload: GetVegetationIndexInput | dict,
    *,
    client: CopernicusClient,
    client_id: str | None,
    client_secret: str | None,
    today: dt.date | None = None,
) -> GetVegetationIndexOutput | ToolErrorResponse:
    """Validate area/time caps, then fetch NDVI statistics with the caller's credentials."""
    req = parse_input(GetVegetationIndexInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        if req.area.type not in ("Polygon", "MultiPolygon"):
            raise FiGeoError("area must be a Polygon or MultiPolygon.")
        today = today or dt.date.today()
        if req.end_date < req.start_date:
            raise FiGeoError("end_date must not be before start_date.")
        if (req.end_date - req.start_date).days + 1 > MAX_NDVI_DAYS:
            raise FiGeoError(f"The time range is limited to {MAX_NDVI_DAYS} days.")
        if req.start_date > today:
            raise FiGeoError("start_date is in the future.")
        geom = parse_geometry_metric(req.area, req.crs, [], MAX_AREA_VERTICES)
        if not geom.is_valid:
            raise FiGeoError("area is not a valid polygon (e.g. self-intersecting).")
        area_km2 = geom.area / 1_000_000
        if area_km2 > MAX_NDVI_AREA_KM2:
            raise FiGeoError(f"area is {area_km2:.1f} km2; the limit is {MAX_NDVI_AREA_KM2:g} km2.")
        if not client_id or not client_secret:
            raise MissingApiKeyError(
                "Copernicus Data Space credentials are required: send your own OAuth client "
                "in the X-Copernicus-Client-Id and X-Copernicus-Client-Secret headers "
                "(stdio: COPERNICUS_CLIENT_ID / COPERNICUS_CLIENT_SECRET)."
            )
        end = min(req.end_date, today)
        intervals, skipped = await client.ndvi_statistics(
            geometry_tm35fin=dict(mapping(geom)),
            start=req.start_date,
            end=end,
            interval_days=req.interval_days,
            max_cloud_coverage=req.max_cloud_coverage,
            client_id=client_id,
            client_secret=client_secret,
        )
    except FiGeoError as exc:
        return exc.to_response(secret_value=client_secret)
    notes = [
        "NDVI from Sentinel-2 L2A (B08-B04)/(B08+B04) at 10 m; cloud, shadow and snow pixels "
        "(SCL 3, 8-11) are masked. Values range -1..1; dense green vegetation is about 0.6-0.9.",
    ]
    if end < req.end_date:
        notes.append(f"end_date was clipped to today ({end.isoformat()}).")
    if not intervals:
        notes.append("No cloud-free observations in the range; try a longer range or summer.")
    return GetVegetationIndexOutput(
        area_km2=round(area_km2, 4),
        start_date=req.start_date.isoformat(),
        end_date=end.isoformat(),
        intervals=intervals,
        skipped_intervals=skipped,
        notes=notes,
    )
