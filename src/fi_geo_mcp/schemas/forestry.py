"""Schemas for query_forest_stands_fi (Metsakeskus open forest data)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from fi_geo_mcp.schemas.common import BBoxInput, DualCoordinate

METSAKESKUS_ATTRIBUTION = (
    "Contains open forest resource data from the Finnish Forest Centre "
    "(Suomen metsakeskus), CC BY 4.0."
)


class QueryForestStandsInput(BaseModel):
    bbox: BBoxInput = Field(
        ...,
        description=(
            "Required bounding box within Finland (EPSG:4326 or EPSG:3067). "
            "Keep bounding boxes small (e.g. 0.5-5 km) for fast WFS queries."
        ),
    )
    limit: int = Field(
        default=10,
        ge=1,
        le=25,
        description="Maximum number of forest stands to return (1-25, default 10).",
    )


class ForestStandSummary(BaseModel):
    stand_id: str = Field(..., description="Metsakeskus stand identifier.")
    area_ha: float | None = Field(default=None, description="Stand area in hectares, if provided.")
    main_tree_species: str | None = Field(
        default=None, description="Dominant tree species code or label."
    )
    fertility_class: str | None = Field(
        default=None, description="Site fertility class (kasvupaikkatyyppi) code."
    )
    development_class: str | None = Field(
        default=None, description="Stand development class (kehitysluokka)."
    )
    mean_age_years: float | None = Field(default=None, description="Mean stand age in years.")
    mean_height_m: float | None = Field(default=None, description="Mean tree height in meters.")
    volume_m3_per_ha: float | None = Field(
        default=None, description="Estimated timber volume (m3/ha)."
    )
    centroid: DualCoordinate | None = Field(
        default=None, description="Representative centroid in both WGS84 and ETRS-TM35FIN."
    )


class QueryHarvestNoticesInput(BaseModel):
    bbox: BBoxInput = Field(
        ...,
        description=(
            "Required bounding box within Finland (EPSG:4326 or EPSG:3067). "
            "Keep it small (e.g. 0.5-5 km) for fast WFS queries."
        ),
    )
    current_only: bool = Field(
        default=True,
        description=(
            "If True (default), return only notices currently in force (VALID_NOW=1). "
            "If False, include historical notices."
        ),
    )
    limit: int = Field(
        default=10,
        ge=1,
        le=25,
        description="Maximum number of notices to return, newest first (1-25, default 10).",
    )


class HarvestNotice(BaseModel):
    notice_id: str = Field(..., description="Forest-use declaration number (e.g. 1-2026-12345).")
    arrival_date: str | None = Field(
        default=None, description="Date the declaration was received (YYYY-MM-DD)."
    )
    in_force: bool | None = Field(
        default=None, description="True if the declaration is currently in force."
    )
    area_ha: float | None = Field(default=None, description="Declared stand area in hectares.")
    cutting_purpose_code: str | None = Field(
        default=None, description="Cutting purpose code (Metsakeskus metsatietostandardi)."
    )
    cutting_method_code: str | None = Field(
        default=None,
        description="Cutting realization practice code, e.g. clear or thinning cut "
        "(Metsakeskus metsatietostandardi).",
    )
    stand_number: str | None = Field(default=None, description="Stand number in the notice.")
    centroid: DualCoordinate | None = Field(
        default=None, description="Representative centroid in both WGS84 and ETRS-TM35FIN."
    )


class QueryHarvestNoticesOutput(BaseModel):
    count: int
    truncated: bool
    notices: list[HarvestNotice]
    attribution: str = Field(default=METSAKESKUS_ATTRIBUTION)


class QueryKeyHabitatsInput(BaseModel):
    bbox: BBoxInput = Field(
        ...,
        description=(
            "Required bounding box within Finland (EPSG:4326 or EPSG:3067). "
            "Keep it small (e.g. 0.5-5 km) for fast WFS queries."
        ),
    )
    limit: int = Field(
        default=10,
        ge=1,
        le=25,
        description="Maximum number of habitat patches to return (1-25, default 10).",
    )


class KeyHabitat(BaseModel):
    habitat_id: str = Field(..., description="Metsakeskus feature identifier.")
    habitat_type_code: str | None = Field(
        default=None,
        description="Special feature (habitat type) code, e.g. Forest Act section 10 "
        "habitats (Metsakeskus metsatietostandardi).",
    )
    habitat_subtype_code: str | None = Field(
        default=None, description="Additional special feature code, if recorded."
    )
    cutting_restriction_code: str | None = Field(
        default=None, description="Cutting restriction code recorded for the patch."
    )
    area_ha: float | None = Field(default=None, description="Patch area in hectares.")
    main_tree_species: str | None = Field(default=None, description="Dominant tree species code.")
    measurement_date: str | None = Field(
        default=None, description="Date the patch was surveyed (YYYY-MM-DD)."
    )
    centroid: DualCoordinate | None = Field(
        default=None, description="Representative centroid in both WGS84 and ETRS-TM35FIN."
    )


class QueryKeyHabitatsOutput(BaseModel):
    count: int
    truncated: bool
    habitats: list[KeyHabitat]
    attribution: str = Field(default=METSAKESKUS_ATTRIBUTION)


class QueryForestStandsOutput(BaseModel):
    count: int
    truncated: bool
    stands: list[ForestStandSummary]
    attribution: str = Field(default=METSAKESKUS_ATTRIBUTION)
