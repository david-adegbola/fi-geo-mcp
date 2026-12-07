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


class QueryForestStandsOutput(BaseModel):
    count: int
    truncated: bool
    stands: list[ForestStandSummary]
    attribution: str = Field(default=METSAKESKUS_ATTRIBUTION)
