"""Finnish Environment Institute (SYKE) open Protected Sites WFS client."""

from __future__ import annotations

from typing import Any

import httpx

from fi_geo_mcp.clients.base import BaseSpatialClient, extract_geometry_centroid
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import UpstreamParseError
from fi_geo_mcp.schemas.environment import ProtectedAreaSummary

SYKE_PROTECTED_SITES_WFS_PATH = "/geoserver/inspire_ps/wfs"
SYKE_PROTECTED_SITES_LAYER = "ps:ProtectedSite"


class SykeClient(BaseSpatialClient):
    """Async client for SYKE INSPIRE Protected Sites / Natura 2000 WFS 2.0.0 API."""

    def __init__(self, *, settings: Settings, http_client: httpx.AsyncClient) -> None:
        super().__init__(
            http_client=http_client,
            base_url=settings.syke_base_url,
        )

    async def query_protected_areas(
        self,
        *,
        bbox_tm35fin: tuple[float, float, float, float],
        limit: int = 10,
    ) -> tuple[list[ProtectedAreaSummary], bool]:
        min_e, min_n, max_e, max_n = bbox_tm35fin
        params: dict[str, Any] = {
            "service": "WFS",
            "version": "2.0.0",
            "request": "GetFeature",
            "typeNames": SYKE_PROTECTED_SITES_LAYER,
            "outputFormat": "application/json",
            "srsName": "EPSG:3067",
            "count": limit,
            "bbox": f"{min_e:.3f},{min_n:.3f},{max_e:.3f},{max_n:.3f},EPSG:3067",
        }
        payload = await self._get_json(
            SYKE_PROTECTED_SITES_WFS_PATH,
            params=params,
            operation="syke_protected_areas",
        )
        raw_features = payload.get("features")
        if not isinstance(raw_features, list):
            raise UpstreamParseError("SYKE WFS response is missing a valid 'features' list.")

        areas = [
            _parse_protected_area_feature(f) for f in raw_features[:limit] if isinstance(f, dict)
        ]
        number_matched = payload.get("numberMatched")
        truncated = (isinstance(number_matched, int) and number_matched > len(areas)) or len(
            raw_features
        ) > limit
        return areas, truncated


def _parse_protected_area_feature(feature: dict[str, Any]) -> ProtectedAreaSummary:
    props = feature.get("properties") if isinstance(feature.get("properties"), dict) else {}
    site_id = str(
        props.get("inspireId")
        or props.get("localId")
        or props.get("naturaCode")
        or feature.get("id")
        or "unknown"
    )
    name = str(props.get("siteName") or props.get("name") or props.get("nimi") or site_id)
    designation_raw = (
        props.get("siteDesignation")
        or props.get("siteProtectionClassification")
        or props.get("designation")
    )
    designation = str(designation_raw) if designation_raw is not None else None
    area_raw = props.get("areaHa") or props.get("area_ha") or props.get("pintaAla")
    area_ha = round(float(area_raw), 2) if isinstance(area_raw, (int, float)) else None

    return ProtectedAreaSummary(
        site_id=site_id,
        name=name,
        designation=designation,
        area_ha=area_ha,
        centroid=extract_geometry_centroid(feature.get("geometry"), crs="EPSG:3067"),
    )
