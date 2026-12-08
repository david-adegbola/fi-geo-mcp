"""Geological Survey of Finland (GTK) superficial deposits (Maaperä) ArcGIS WFS client."""

from __future__ import annotations

import re
from typing import Any

import httpx

from fi_geo_mcp.clients.base import BaseSpatialClient, extract_geometry_centroid
from fi_geo_mcp.clients.wfs import fetch_wfs_features, lower_props, prop_float, prop_str
from fi_geo_mcp.config import Settings
from fi_geo_mcp.schemas.soil import SoilClass, SoilPolygon, SoilScale

GTK_MAAPERA_WFS_PATH = "/arcgis/services/Rajapinnat/GTK_Maapera_WFS/MapServer/WFSServer"
GTK_SOIL_LAYERS: dict[SoilScale, str] = {
    "200k": "Rajapinnat_GTK_Maapera_WFS:maapera_200k_maalajit",
    "20k": "Rajapinnat_GTK_Maapera_WFS:maapera_20k_maalajit",
}
# GTK soil codes are hierarchical: the first four digits give the main group.
_CLASS_BY_PREFIX: dict[str, SoilClass] = {
    "1951": "bedrock",
    "1952": "till",
    "1953": "coarse_grained",
    "1954": "fine_grained",
    "1955": "organic",
}
_WATER_CODE = "195603"
_TRAILING_RT = re.compile(r"\s+RT$")

WGS84BBox = tuple[float, float, float, float]


class GtkClient(BaseSpatialClient):
    """Async client for the GTK open soil map WFS (ArcGIS, GeoJSON in EPSG:4326; no key)."""

    def __init__(self, *, settings: Settings, http_client: httpx.AsyncClient) -> None:
        super().__init__(http_client=http_client, base_url=settings.gtk_base_url)

    async def query_soil(
        self, *, bbox_wgs84: WGS84BBox, scale: SoilScale = "200k", limit: int = 10
    ) -> tuple[list[SoilPolygon], bool]:
        min_lon, min_lat, max_lon, max_lat = bbox_wgs84
        # ArcGIS WFS 2.0 only filters reliably in EPSG:4326, with latitude first.
        bbox_param = (
            f"{min_lat:.6f},{min_lon:.6f},{max_lat:.6f},{max_lon:.6f},urn:ogc:def:crs:EPSG::4326"
        )
        features, truncated = await fetch_wfs_features(
            self,
            path=GTK_MAAPERA_WFS_PATH,
            layer=GTK_SOIL_LAYERS[scale],
            bbox_tm35fin=None,
            bbox_param=bbox_param,
            output_format="GEOJSON",
            srs_name=None,
            limit=limit,
            operation="gtk_soil",
        )
        return [_parse_soil(feature) for feature in features], truncated


def soil_class(code: Any) -> SoilClass:
    """Map a GTK soil code (e.g. 195413 Savi) to a coarse class."""
    text = str(code).strip() if code is not None else ""
    if text == _WATER_CODE:
        return "water"
    return _CLASS_BY_PREFIX.get(text[:4], "other")


def _clean_name(value: str | None) -> str | None:
    return _TRAILING_RT.sub("", value) if value else value


def _parse_soil(feature: dict[str, Any]) -> SoilPolygon:
    props = lower_props(feature)
    surface_code = props.get("pintamaalaji_koodi")
    base_code = props.get("pohjamaalaji_koodi")
    surface_class = soil_class(surface_code)
    area_m2 = prop_float(props, "shape.area", ndigits=1)
    landform = prop_str(props, "muodostuma")
    return SoilPolygon(
        polygon_id=prop_str(props, "gmlid", "objectid") or str(feature.get("id") or "unknown"),
        surface_soil=_clean_name(prop_str(props, "pintamaalaji")) or "unknown",
        surface_soil_class=surface_class,
        base_soil=_clean_name(prop_str(props, "pohjamaalaji")),
        base_soil_class=soil_class(base_code) if base_code is not None else None,
        is_peat=surface_class == "organic",
        landform=None if landform in (None, "null") else landform,
        polygon_area_ha=round(area_m2 / 10_000, 2) if area_m2 is not None else None,
        centroid=extract_geometry_centroid(feature.get("geometry"), crs="EPSG:4326"),
    )
