"""Finnish Forest Centre (Metsakeskus) open forest stand WFS client."""

from __future__ import annotations

from typing import Any

import httpx

from fi_geo_mcp.clients.base import BaseSpatialClient, extract_geometry_centroid
from fi_geo_mcp.clients.wfs import (
    BBoxTM35FIN,
    fetch_wfs_features,
    lower_props,
    prop_date,
    prop_float,
    prop_str,
)
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import UpstreamParseError
from fi_geo_mcp.schemas.forestry import ForestStandSummary, HarvestNotice, KeyHabitat

METSAKESKUS_STAND_WFS_PATH = "/rajapinnat/v1/stand/ows"
METSAKESKUS_STAND_LAYER = "v1:stand"
METSAKESKUS_FOREST_USE_WFS_PATH = "/rajapinnat/v1/forestusedeclaration/ows"
METSAKESKUS_FOREST_USE_LAYER = "v1:forestusedeclaration"
METSAKESKUS_HABITAT_WFS_PATH = "/rajapinnat/v1/habitat/ows"
METSAKESKUS_HABITAT_LAYER = "v1:habitat"


class MetsakeskusClient(BaseSpatialClient):
    """Async client for Metsakeskus open forest stand WFS 2.0.0 GeoJSON API (no API key)."""

    def __init__(self, *, settings: Settings, http_client: httpx.AsyncClient) -> None:
        super().__init__(
            http_client=http_client,
            base_url=settings.metsakeskus_base_url,
        )

    async def query_forest_stands(
        self,
        *,
        bbox_tm35fin: tuple[float, float, float, float],
        limit: int = 10,
    ) -> tuple[list[ForestStandSummary], bool]:
        min_e, min_n, max_e, max_n = bbox_tm35fin
        params: dict[str, Any] = {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": METSAKESKUS_STAND_LAYER,
            "outputFormat": "application/json",
            "srsName": "EPSG:3067",
            "count": limit,
            "bbox": f"{min_e:.3f},{min_n:.3f},{max_e:.3f},{max_n:.3f},EPSG:3067",
        }
        payload = await self._get_json(
            METSAKESKUS_STAND_WFS_PATH,
            params=params,
            operation="metsakeskus_forest_stands",
        )
        raw_features = payload.get("features")
        if not isinstance(raw_features, list):
            raise UpstreamParseError("Metsakeskus WFS response is missing a valid 'features' list.")

        stands = [_parse_stand_feature(f) for f in raw_features[:limit] if isinstance(f, dict)]
        number_matched = payload.get("numberMatched")
        truncated = (isinstance(number_matched, int) and number_matched > len(stands)) or len(
            raw_features
        ) > limit
        return stands, truncated

    async def query_harvest_notices(
        self,
        *,
        bbox_tm35fin: BBoxTM35FIN,
        limit: int = 10,
        current_only: bool = True,
    ) -> tuple[list[HarvestNotice], bool]:
        features, truncated = await fetch_wfs_features(
            self,
            path=METSAKESKUS_FOREST_USE_WFS_PATH,
            layer=METSAKESKUS_FOREST_USE_LAYER,
            bbox_tm35fin=bbox_tm35fin,
            limit=limit,
            operation="metsakeskus_harvest_notices",
            extra_params={"sortBy": "DECLARATIONARRIVALDATE DESC"},
            cql_filter="VALID_NOW=1" if current_only else None,
        )
        return [_parse_harvest_notice(f) for f in features], truncated

    async def query_key_habitats(
        self,
        *,
        bbox_tm35fin: BBoxTM35FIN,
        limit: int = 10,
    ) -> tuple[list[KeyHabitat], bool]:
        features, truncated = await fetch_wfs_features(
            self,
            path=METSAKESKUS_HABITAT_WFS_PATH,
            layer=METSAKESKUS_HABITAT_LAYER,
            bbox_tm35fin=bbox_tm35fin,
            limit=limit,
            operation="metsakeskus_key_habitats",
        )
        return [_parse_key_habitat(f) for f in features], truncated


def _parse_key_habitat(feature: dict[str, Any]) -> KeyHabitat:
    props = lower_props(feature)
    return KeyHabitat(
        habitat_id=str(feature.get("id") or prop_str(props, "standnumber") or "unknown"),
        habitat_type_code=prop_str(props, "specialfeaturecode"),
        habitat_subtype_code=prop_str(props, "specialfeatureadditionalcode"),
        cutting_restriction_code=prop_str(props, "cuttingrestriction"),
        area_ha=prop_float(props, "area", ndigits=3),
        main_tree_species=prop_str(props, "maintreespecies"),
        measurement_date=prop_date(props, "measurementdate"),
        centroid=extract_geometry_centroid(feature.get("geometry"), crs="EPSG:3067"),
    )


def _parse_harvest_notice(feature: dict[str, Any]) -> HarvestNotice:
    props = lower_props(feature)
    valid_now = props.get("valid_now")
    stand = prop_str(props, "standnumber")
    extension = prop_str(props, "standnumberextension")
    if stand and extension and extension != "0":
        stand = f"{stand}.{extension}"
    return HarvestNotice(
        notice_id=(
            prop_str(props, "forestusedeclarationnumber") or str(feature.get("id") or "unknown")
        ),
        arrival_date=prop_date(props, "declarationarrivaldate"),
        in_force=bool(valid_now) if isinstance(valid_now, (int, float)) else None,
        area_ha=prop_float(props, "area"),
        cutting_purpose_code=prop_str(props, "cuttingpurpose"),
        cutting_method_code=prop_str(props, "cuttingrealizationpractice"),
        stand_number=stand,
        centroid=extract_geometry_centroid(feature.get("geometry"), crs="EPSG:3067"),
    )


def _opt_float(props: dict[str, Any], *keys: str) -> float | None:
    for key in keys:
        val = props.get(key)
        if isinstance(val, (int, float)):
            return round(float(val), 2)
    return None


def _opt_str(props: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        val = props.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return None


def _parse_stand_feature(feature: dict[str, Any]) -> ForestStandSummary:
    raw_props = feature.get("properties")
    props = (
        {str(key).lower(): value for key, value in raw_props.items()}
        if isinstance(raw_props, dict)
        else {}
    )
    stand_id = str(props.get("standid") or props.get("standId") or feature.get("id") or "unknown")
    return ForestStandSummary(
        stand_id=stand_id,
        area_ha=_opt_float(props, "area", "areaHa"),
        main_tree_species=_opt_str(props, "maintreespecies", "mainTreeSpecies"),
        fertility_class=_opt_str(props, "fertilityclass", "fertilityClass"),
        development_class=_opt_str(props, "developmentclass", "developmentClass"),
        mean_age_years=_opt_float(props, "meanage", "meanAge"),
        mean_height_m=_opt_float(props, "meanheight", "meanHeight"),
        volume_m3_per_ha=_opt_float(props, "volume", "totalVolume"),
        centroid=extract_geometry_centroid(feature.get("geometry"), crs="EPSG:3067"),
    )
