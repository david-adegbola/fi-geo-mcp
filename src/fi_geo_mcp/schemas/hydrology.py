"""Schemas for query_groundwater_flood_fi (SYKE groundwater areas and flood hazard maps)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from fi_geo_mcp.schemas.common import BBoxInput, DualCoordinate
from fi_geo_mcp.schemas.environment import SYKE_ATTRIBUTION

HydrologyTheme = Literal["groundwater", "flood"]
FloodType = Literal["river", "sea"]
FloodReturnPeriod = Literal[20, 100, 1000]


class QueryGroundwaterFloodInput(BaseModel):
    bbox: BBoxInput = Field(
        ...,
        description=(
            "Required bounding box within Finland (EPSG:4326 or EPSG:3067). "
            "Keep it small (e.g. 0.5-5 km) for fast WFS queries."
        ),
    )
    include: list[HydrologyTheme] | None = Field(
        default=None,
        description="Themes to query: groundwater, flood. Defaults to both.",
    )
    limit: int = Field(
        default=10,
        ge=1,
        le=25,
        description="Maximum number of groundwater areas to return (1-25, default 10).",
    )


class GroundwaterArea(BaseModel):
    area_code: str = Field(..., description="SYKE groundwater area code (pohjavesialuetunnus).")
    name: str = Field(..., description="Groundwater area name.")
    subtype: str | None = Field(
        default=None,
        description="Pohjavesialue (whole area) or Muodostumisalue (recharge zone).",
    )
    area_class: str | None = Field(
        default=None, description="Class: 1, 1E, 2, 2E or E (1 = important for water supply)."
    )
    area_class_description: str | None = Field(default=None, description="Class meaning.")
    municipality: str | None = Field(default=None, description="Municipality name.")
    quantitative_status: str | None = Field(default=None, description="Quantitative status.")
    chemical_status: str | None = Field(default=None, description="Chemical status.")
    at_risk: str | None = Field(default=None, description="Overall risk assessment.")
    recharge_m3_per_day: float | None = Field(
        default=None, description="Estimated groundwater recharge (m3/day)."
    )
    area_km2: float | None = Field(default=None, description="Area in km2.")
    centroid: DualCoordinate | None = Field(
        default=None, description="Representative centroid in both WGS84 and ETRS-TM35FIN."
    )


class FloodZoneExposure(BaseModel):
    flood_type: FloodType = Field(..., description="river (vesistötulva) or sea (meritulva).")
    return_period_years: FloodReturnPeriod = Field(
        ..., description="Flood return period, e.g. 100 = 1 % annual probability."
    )
    intersects: bool = Field(..., description="True if mapped flood depth zones touch the bbox.")
    depth_classes: list[str] = Field(
        default_factory=list,
        description=(
            "Water-depth classes in the bbox, deepest first (e.g. '1 - 2 m'); the deepest is "
            "always included, shallower ones may be omitted."
        ),
    )
    protected_by_structures: bool = Field(
        default=False,
        description="True if part of the zone is protected by permanent flood defences.",
    )


class Watercourse(BaseModel):
    watercourse_id: str = Field(..., description="SYKE watercourse link number (uomanro).")
    length_m: float | None = Field(default=None, description="Link length in metres.")
    wider_than_5m_length_m: float | None = Field(
        default=None, description="Length of the sections wider than 5 m."
    )
    main_basin_no: int | None = Field(
        default=None, description="Main river basin number (päävesistöalue)."
    )


class FloodRiskArea(BaseModel):
    name: str
    significance: str | None = Field(default=None, description="E.g. Merkittävä tulvariskialue.")
    flood_types: str | None = None


class QueryGroundwaterFloodOutput(BaseModel):
    groundwater_areas: list[GroundwaterArea] = Field(default_factory=list)
    groundwater_truncated: bool = False
    flood_mapped: dict[str, str | None] = Field(
        default_factory=dict,
        description=(
            "Flood types (river, sea) whose hazard mapping covers the bbox, with the map name. "
            "Absent type = not mapped there, which does not mean no flood risk."
        ),
    )
    flood_zones: list[FloodZoneExposure] = Field(default_factory=list)
    flood_risk_areas: list[FloodRiskArea] = Field(default_factory=list)
    warnings: list[str] = Field(
        default_factory=list, description="Per-layer failures; other results are still valid."
    )
    attribution: str = Field(default=SYKE_ATTRIBUTION)
