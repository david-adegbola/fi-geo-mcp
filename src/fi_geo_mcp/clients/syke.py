"""Finnish Environment Institute (SYKE) open Protected Sites WFS client."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from fi_geo_mcp.area import SearchArea
from fi_geo_mcp.clients.base import BaseSpatialClient, extract_geometry_centroid
from fi_geo_mcp.clients.wfs import (
    feature_distance,
    fetch_wfs_features,
    lower_props,
    prop_float,
    prop_str,
)
from fi_geo_mcp.config import Settings
from fi_geo_mcp.schemas.environment import ProtectedAreaSummary
from fi_geo_mcp.schemas.hydrology import (
    FloodReturnPeriod,
    FloodRiskArea,
    FloodType,
    FloodZoneExposure,
    GroundwaterArea,
    Watercourse,
)

SYKE_PROTECTED_SITES_WFS_PATH = "/geoserver/inspire_ps/wfs"
SYKE_PROTECTED_SITES_LAYERS = (
    "inspire_ps:PS.ProtectedSitesSpecialAreaOfConservation",
    "inspire_ps:PS.ProtectedSitesSpecialProtectionArea",
    "inspire_ps:PS.ProtectedSitesProposedSiteOfCommunityImportance",
    "inspire_ps:PS.ProtectedSitesEramaaAlue",
    "inspire_ps:PS.ProtectedSitesValtionOmistamaLuonnonsuojelualue",
    "inspire_ps:PS.ProtectedSitesYksityistenMaillaOlevaLuonnonsuojelualue",
)


class SykeClient(BaseSpatialClient):
    """Async client for SYKE INSPIRE Protected Sites / Natura 2000 WFS 2.0.0 API."""

    def __init__(self, *, settings: Settings, http_client: httpx.AsyncClient) -> None:
        super().__init__(
            http_client=http_client,
            base_url=settings.syke_base_url,
        )
        self.water = SykeWaterQueries(self)

    async def query_protected_areas(
        self, *, area: SearchArea, limit: int = 10
    ) -> tuple[list[ProtectedAreaSummary], bool]:
        layer_results = await asyncio.gather(
            *(
                fetch_wfs_features(
                    self,
                    path=SYKE_PROTECTED_SITES_WFS_PATH,
                    layer=layer,
                    area=area,
                    limit=limit,
                    operation="syke_protected_areas",
                )
                for layer in SYKE_PROTECTED_SITES_LAYERS
            )
        )
        areas = [
            _parse_protected_area_feature(feature)
            for features, _ in layer_results
            for feature in features
        ]
        if area.is_circle:
            areas.sort(key=lambda a: a.distance_m if a.distance_m is not None else 0.0)
        truncated = len(areas) > limit or any(
            layer_truncated for _, layer_truncated in layer_results
        )
        return areas[:limit], truncated


def _parse_protected_area_feature(feature: dict[str, Any]) -> ProtectedAreaSummary:
    props = feature.get("properties") if isinstance(feature.get("properties"), dict) else {}
    site_id = str(
        props.get("inspireId")
        or props.get("localId")
        or props.get("naturaCode")
        or props.get("naturatunnus")
        or props.get("suojeluperustetunnus")
        or props.get("lsaluetunnus")
        or props.get("kohdeid")
        or feature.get("id")
        or "unknown"
    )
    name = str(
        props.get("siteName")
        or props.get("name")
        or props.get("nimisuomi")
        or props.get("nimi")
        or site_id
    )
    designation_raw = (
        props.get("siteDesignation")
        or props.get("siteProtectionClassification")
        or props.get("designation")
        or props.get("aluetyyppi")
        or props.get("tyyppinimi")
        or props.get("tyyppilyhenne")
    )
    designation = str(designation_raw) if designation_raw is not None else None
    area_raw = (
        props.get("areaHa")
        or props.get("area_ha")
        or props.get("pintaAla")
        or props.get("paatospala_ha")
    )
    if isinstance(area_raw, (int, float)):
        area_ha = round(float(area_raw), 2)
    else:
        area_m2 = props.get("area_m2") or props.get("shape_area")
        area_ha = round(float(area_m2) / 10_000, 2) if isinstance(area_m2, (int, float)) else None

    return ProtectedAreaSummary(
        site_id=site_id,
        name=name,
        designation=designation,
        area_ha=area_ha,
        distance_m=feature_distance(feature),
        centroid=extract_geometry_centroid(feature.get("geometry"), crs="EPSG:3067"),
    )


SYKE_GROUNDWATER_WFS_PATH = "/geoserver/inspire_ge/wfs"
SYKE_GROUNDWATER_LAYER = "inspire_ge:GE.Groundwaterbody"
SYKE_FLOOD_WFS_PATH = "/geoserver/inspire_nz/wfs"
SYKE_HYDRO_WFS_PATH = "/geoserver/inspire_hy/wfs"
SYKE_WATERCOURSE_LAYER = "inspire_hy:HY.Network.WatercourseLink"
SYKE_FLOOD_RISK_LAYER = "inspire_nz:NZ.Merkittavat_tulvariskialueet"
_FLOOD_TYPE_LAYER_NAME: dict[FloodType, str] = {"river": "Vesistotulva", "sea": "Meritulva"}
FLOOD_RETURN_PERIODS: tuple[FloodReturnPeriod, ...] = (20, 100, 1000)
_FLOOD_ZONE_SAMPLE = 25
# syvsuojluokka_id: 0 dry land, 1-11 water depth classes, 12 behind permanent flood
# defences, 99 permanent water body.
_DEPTH_CLASS_FILTER = "syvsuojluokka_id BETWEEN 1 AND 11"
_PROTECTED_FILTER = "syvsuojluokka_id = 12"


def _server_side_circle(area: SearchArea) -> dict[str, Any]:
    """For layers fetched without geometry: let GeoServer test the circle (CQL DWITHIN)."""
    return {"cql_filter": "INCLUDE", "geometry_column": "geom"} if area.is_circle else {}


def flood_zone_layer(flood_type: FloodType, return_period: int) -> str:
    name = _FLOOD_TYPE_LAYER_NAME[flood_type]
    return f"inspire_nz:NZ.Tulvavaaravyohykkeet_{name}_1_{return_period}a"


def flood_mapped_layer(flood_type: FloodType) -> str:
    return f"inspire_nz:NZ.Tulvavaarakartoitetut_alueet_{_FLOOD_TYPE_LAYER_NAME[flood_type]}"


class SykeWaterQueries:
    """Groundwater and flood-hazard queries against SYKE INSPIRE WFS (GE and NZ themes)."""

    def __init__(self, client: BaseSpatialClient) -> None:
        self._client = client

    async def groundwater_areas(
        self, *, area: SearchArea, limit: int
    ) -> tuple[list[GroundwaterArea], bool]:
        features, truncated = await fetch_wfs_features(
            self._client,
            path=SYKE_GROUNDWATER_WFS_PATH,
            layer=SYKE_GROUNDWATER_LAYER,
            area=area,
            limit=limit,
            operation="syke_groundwater",
        )
        return [_parse_groundwater(f) for f in features], truncated

    async def flood_mapped(self, *, area: SearchArea, flood_type: FloodType) -> str | None:
        """Name of the flood hazard map covering the bbox, or None if unmapped."""
        features, _ = await fetch_wfs_features(
            self._client,
            path=SYKE_FLOOD_WFS_PATH,
            layer=flood_mapped_layer(flood_type),
            area=area,
            limit=1,
            operation="syke_flood_mapped",
            extra_params={"propertyName": "nimi"},
            **_server_side_circle(area),
        )
        if not features:
            return None
        return prop_str(lower_props(features[0]), "nimi") or "unnamed flood hazard map"

    async def flood_zone(
        self, *, area: SearchArea, flood_type: FloodType, return_period: FloodReturnPeriod
    ) -> FloodZoneExposure:
        layer = flood_zone_layer(flood_type, return_period)
        depth_features, protected_features = await asyncio.gather(
            self._flood_zone_features(
                area=area,
                layer=layer,
                class_filter=_DEPTH_CLASS_FILTER,
                limit=_FLOOD_ZONE_SAMPLE,
            ),
            self._flood_zone_features(
                area=area, layer=layer, class_filter=_PROTECTED_FILTER, limit=1
            ),
        )
        depths: list[str] = []
        for feature in depth_features:  # sorted deepest first
            depth = prop_str(lower_props(feature), "syvsuojluokka")
            if depth and depth not in depths:
                depths.append(depth)
        return FloodZoneExposure(
            flood_type=flood_type,
            return_period_years=return_period,
            intersects=bool(depths),
            depth_classes=depths,
            protected_by_structures=bool(protected_features),
        )

    async def _flood_zone_features(
        self, *, area: SearchArea, layer: str, class_filter: str, limit: int
    ) -> list[dict[str, Any]]:
        features, _ = await fetch_wfs_features(
            self._client,
            path=SYKE_FLOOD_WFS_PATH,
            layer=layer,
            area=area,
            limit=limit,
            operation="syke_flood_zone",
            cql_filter=class_filter,
            geometry_column="geom",
            extra_params={
                "propertyName": "syvsuojluokka,syvsuojluokka_id",
                "sortBy": "syvsuojluokka_id D",
            },
        )
        return features

    async def watercourses(self, *, area: SearchArea, limit: int) -> tuple[list[Watercourse], bool]:
        features, truncated = await fetch_wfs_features(
            self._client,
            path=SYKE_HYDRO_WFS_PATH,
            layer=SYKE_WATERCOURSE_LAYER,
            area=area,
            limit=limit,
            operation="syke_watercourses",
            extra_params={"propertyName": "uomanro,pituus_m,pituusyli5mlev_m,paavesistoaluenro"},
            **_server_side_circle(area),
        )
        courses = []
        for feature in features:
            props = lower_props(feature)
            basin = props.get("paavesistoaluenro")
            courses.append(
                Watercourse(
                    watercourse_id=prop_str(props, "uomanro") or str(feature.get("id")),
                    length_m=prop_float(props, "pituus_m", ndigits=1),
                    wider_than_5m_length_m=prop_float(props, "pituusyli5mlev_m", ndigits=1),
                    main_basin_no=basin if isinstance(basin, int) else None,
                )
            )
        return courses, truncated

    async def flood_risk_areas(self, *, area: SearchArea) -> list[FloodRiskArea]:
        features, _ = await fetch_wfs_features(
            self._client,
            path=SYKE_FLOOD_WFS_PATH,
            layer=SYKE_FLOOD_RISK_LAYER,
            area=area,
            limit=10,
            operation="syke_flood_risk_areas",
            extra_params={"propertyName": "nimi,merkittavyys,tulvatyyppi"},
            **_server_side_circle(area),
        )
        areas = []
        for feature in features:
            props = lower_props(feature)
            areas.append(
                FloodRiskArea(
                    name=prop_str(props, "nimi") or "unnamed",
                    significance=prop_str(props, "merkittavyys"),
                    flood_types=prop_str(props, "tulvatyyppi"),
                )
            )
        return areas


def _parse_groundwater(feature: dict[str, Any]) -> GroundwaterArea:
    props = lower_props(feature)
    code = prop_str(props, "muodaluetunnus", "tunnus") or str(feature.get("id") or "unknown")
    subtype = prop_str(props, "subtype")
    area = (
        prop_float(props, "palamuodaluepisara_km2")
        if subtype == "Muodostumisalue"
        else prop_float(props, "palapvaluepisara_km2")
    )
    return GroundwaterArea(
        area_code=code,
        name=prop_str(props, "nimi") or code,
        subtype=subtype,
        area_class=prop_str(props, "alueluokka"),
        area_class_description=prop_str(props, "alueluokka_selite"),
        municipality=prop_str(props, "kuntanimi"),
        quantitative_status=prop_str(props, "tilamaara"),
        chemical_status=prop_str(props, "tilakemia"),
        at_risk=prop_str(props, "kokonaisriski"),
        recharge_m3_per_day=prop_float(props, "muodostumisarvio", ndigits=0),
        area_km2=area if area is not None else prop_float(props, "palapvaluepisara_km2"),
        distance_m=feature_distance(feature),
        centroid=extract_geometry_centroid(feature.get("geometry"), crs="EPSG:3067"),
    )
