"""Geological Survey of Finland (GTK) superficial deposits (Maaperä) ArcGIS REST client."""

from __future__ import annotations

import re
from typing import Any

import httpx

from fi_geo_mcp.area import SearchArea
from fi_geo_mcp.clients.base import BaseSpatialClient, extract_geometry_centroid
from fi_geo_mcp.clients.wfs import lower_props, prop_float, prop_str
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import UpstreamHttpError
from fi_geo_mcp.schemas.soil import SoilClass, SoilPolygon, SoilScale

# The ArcGIS REST query endpoint of the same service. Unlike its WFS facade it tests real
# geometry intersection (the WFS bbox filter matches on envelopes and returned e.g. the whole
# Gulf of Finland water polygon, ~10 MB, for central Helsinki) and can omit geometry.
GTK_MAAPERA_REST_PATH = "/arcgis/rest/services/Rajapinnat/GTK_Maapera_WFS/MapServer"
GTK_SOIL_LAYERS: dict[SoilScale, tuple[int, str]] = {
    "200k": (49, "maapera_200k_maalajit"),
    "20k": (44, "maapera_20k_maalajit"),
}
# Centroids are fetched only for polygons up to this size; a centroid of a huge polygon
# (a sea or lake basin) says nothing about the searched area and its geometry is megabytes.
CENTROID_MAX_AREA_M2 = 25_000_000
# Geometry for centroids and distances is simplified to about 10 m.
_GEOMETRY_SIMPLIFY_M = 10
# GTK soil codes are hierarchical: the first four digits give the main group.
_CLASS_BY_PREFIX: dict[str, SoilClass] = {
    "1951": "bedrock",
    "1952": "till",
    "1953": "coarse_grained",
    "1954": "fine_grained",
    "1955": "organic",
}
_WATER_CODE = "195603"
_UNMAPPED_CODE = "195602"  # Kartoittamaton (0): not mapped, often built-up land
_TRAILING_RT = re.compile(r"\s+RT$")


class GtkClient(BaseSpatialClient):
    """Async client for the GTK open soil map (ArcGIS REST query, EPSG:3067; no key)."""

    def __init__(self, *, settings: Settings, http_client: httpx.AsyncClient) -> None:
        super().__init__(http_client=http_client, base_url=settings.gtk_base_url)

    async def query_soil(
        self, *, area: SearchArea, scale: SoilScale = "200k", limit: int = 10
    ) -> tuple[list[SoilPolygon], bool]:
        layer_id, layer_name = GTK_SOIL_LAYERS[scale]
        query_path = f"{GTK_MAAPERA_REST_PATH}/{layer_id}/query"
        if area.centre is not None and area.radius_m is not None:
            # ArcGIS tests the true distance to each polygon on the server.
            east, north = area.centre
            spatial: dict[str, str] = {
                "geometry": f"{east:.2f},{north:.2f}",
                "geometryType": "esriGeometryPoint",
                "distance": f"{area.radius_m:.2f}",
                "units": "esriSRUnit_Meter",
            }
        else:
            min_e, min_n, max_e, max_n = area.bbox
            spatial = {
                "geometry": f"{min_e:.2f},{min_n:.2f},{max_e:.2f},{max_n:.2f}",
                "geometryType": "esriGeometryEnvelope",
            }
        payload = await self._get_json(
            query_path,
            params={
                "f": "json",
                **spatial,
                "inSR": "3067",
                "spatialRel": "esriSpatialRelIntersects",
                "outFields": "*",
                "returnGeometry": "false",
            },
            operation="gtk_soil",
        )
        # No server-side paging: resultRecordCount makes the 1:20 000 layer fail with HTTP 400
        # intermittently. Attribute-only rows are small, so cut to the limit here.
        _raise_for_arcgis_error(payload, "gtk_soil")
        rows = [f.get("attributes") or {} for f in payload.get("features") or []]
        truncated = len(rows) > limit or bool(payload.get("exceededTransferLimit"))
        rows = rows[:limit]

        geometries: dict[str, dict[str, Any]] = {}
        small_ids = [
            str(row["OBJECTID"])
            for row in rows
            if row.get("OBJECTID") is not None
            and (prop_float(lower_props({"properties": row}), "shape.area") or 0)
            <= CENTROID_MAX_AREA_M2
        ]
        if small_ids:
            geo = await self._get_json(
                query_path,
                params={
                    "f": "geojson",
                    "objectIds": ",".join(small_ids),
                    "outFields": "OBJECTID",
                    "returnGeometry": "true",
                    "outSR": "3067",
                    "maxAllowableOffset": str(_GEOMETRY_SIMPLIFY_M),
                    "geometryPrecision": "1",
                },
                operation="gtk_soil_geometry",
            )
            _raise_for_arcgis_error(geo, "gtk_soil_geometry")
            for feature in geo.get("features") or []:
                oid = (feature.get("properties") or {}).get("OBJECTID", feature.get("id"))
                if oid is not None and feature.get("geometry"):
                    geometries[str(oid)] = feature["geometry"]

        polygons = []
        for row in rows:
            geometry = geometries.get(str(row.get("OBJECTID")))
            polygon = _parse_soil(row, layer_name, geometry)
            if geometry is not None and area.is_circle:
                polygon.distance_m = area.locate(geometry)[1]
            polygons.append(polygon)
        if area.is_circle:
            # Polygons without geometry are the large ones; they usually contain the point.
            polygons.sort(key=lambda p: p.distance_m if p.distance_m is not None else 0.0)
        return polygons, truncated


def _raise_for_arcgis_error(payload: dict[str, Any], operation: str) -> None:
    """ArcGIS REST reports failures as HTTP 200 with an `error` object."""
    error = payload.get("error")
    if isinstance(error, dict):
        raise UpstreamHttpError(
            f"GTK soil service returned an error during {operation}.",
            details={"operation": operation, "upstream_code": error.get("code")},
        )


def soil_class(code: Any) -> SoilClass:
    """Map a GTK soil code (e.g. 195413 Savi) to a coarse class."""
    text = str(code).strip() if code is not None else ""
    if text == _WATER_CODE:
        return "water"
    if text == _UNMAPPED_CODE:
        return "unmapped"
    return _CLASS_BY_PREFIX.get(text[:4], "other")


def _clean_name(value: str | None) -> str | None:
    return _TRAILING_RT.sub("", value) if value else value


def _parse_soil(
    attributes: dict[str, Any], layer_name: str, geometry: dict[str, Any] | None
) -> SoilPolygon:
    props = lower_props({"properties": attributes})
    surface_code = props.get("pintamaalaji_koodi")
    base_code = props.get("pohjamaalaji_koodi")
    surface_class = soil_class(surface_code)
    area_m2 = prop_float(props, "shape.area", ndigits=1)
    landform = prop_str(props, "muodostuma")
    return SoilPolygon(
        polygon_id=f"{layer_name}.{props['objectid']}"
        if props.get("objectid") is not None
        else "unknown",
        surface_soil=_clean_name(prop_str(props, "pintamaalaji")) or "unknown",
        surface_soil_class=surface_class,
        base_soil=_clean_name(prop_str(props, "pohjamaalaji")),
        base_soil_class=soil_class(base_code) if base_code is not None else None,
        is_peat=surface_class == "organic",
        landform=None if landform in (None, "null") else landform,
        polygon_area_ha=round(area_m2 / 10_000, 2) if area_m2 is not None else None,
        centroid=extract_geometry_centroid(geometry, crs="EPSG:3067") if geometry else None,
    )
