"""Schemas for query_forest_stands_fi (Metsakeskus open forest data)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from fi_geo_mcp.schemas.common import DISTANCE_DESCRIPTION, AreaInput, AreaResult, DualCoordinate

METSAKESKUS_ATTRIBUTION = (
    "Contains open forest resource data from the Finnish Forest Centre "
    "(Suomen metsakeskus), CC BY 4.0."
)


class CodeLabel(BaseModel):
    """Labels for a Metsakeskus code (see fi_geo_mcp.forest_codes)."""

    fi: str | None = Field(default=None, description="Official Finnish label (Metsarekisteri).")
    sv: str | None = Field(default=None, description="Official Swedish label (Metsarekisteri).")
    en: str | None = Field(
        default=None,
        description="English label translated by fi-geo-mcp; null where none is provided.",
    )


def _label_field(what: str) -> Any:
    return Field(
        default=None,
        description=(
            f"Labels for {what} from the official Metsakeskus code list; null when the code "
            "is missing or not in the list (the code is still returned)."
        ),
    )


class QueryForestStandsInput(AreaInput):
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
        default=None, description="Dominant tree species code (paapuulaji), e.g. 1 = pine."
    )
    main_tree_species_label: CodeLabel | None = _label_field("main_tree_species")
    fertility_class: str | None = Field(
        default=None, description="Site fertility class code (kasvupaikkaluokka), 1-8."
    )
    fertility_class_label: CodeLabel | None = _label_field("fertility_class")
    development_class: str | None = Field(
        default=None, description="Stand development class code (kehitysluokka), e.g. 02."
    )
    development_class_label: CodeLabel | None = _label_field("development_class")
    mean_age_years: float | None = Field(default=None, description="Mean stand age in years.")
    mean_height_m: float | None = Field(default=None, description="Mean tree height in meters.")
    volume_m3_per_ha: float | None = Field(
        default=None, description="Estimated timber volume (m3/ha)."
    )
    measurement_date: str | None = Field(
        default=None,
        description="When the stand was last inventoried (YYYY-MM-DD); can be decades old.",
    )
    tree_data_date: str | None = Field(
        default=None,
        description=(
            "Date the tree values (age, height, volume) refer to (YYYY-MM-DD). Metsakeskus "
            "updates them with growth models, so it is usually later than measurement_date: "
            "the values are model estimates, not measurements at that date."
        ),
    )
    distance_m: float | None = Field(default=None, description=DISTANCE_DESCRIPTION)
    centroid: DualCoordinate | None = Field(
        default=None, description="Representative centroid in both WGS84 and ETRS-TM35FIN."
    )


class QueryHarvestNoticesInput(AreaInput):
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
        default=None, description="Cutting purpose code (hakkuun tarkoitus), e.g. 3."
    )
    cutting_purpose_label: CodeLabel | None = _label_field("cutting_purpose_code")
    cutting_method_code: str | None = Field(
        default=None,
        description="Cutting method code (hakkuun toteuttamistapa), e.g. 5 = clear cutting.",
    )
    cutting_method_label: CodeLabel | None = _label_field("cutting_method_code")
    stand_number: str | None = Field(default=None, description="Stand number in the notice.")
    distance_m: float | None = Field(default=None, description=DISTANCE_DESCRIPTION)
    centroid: DualCoordinate | None = Field(
        default=None, description="Representative centroid in both WGS84 and ETRS-TM35FIN."
    )


class QueryHarvestNoticesOutput(AreaResult):
    count: int
    truncated: bool
    notices: list[HarvestNotice]
    attribution: str = Field(default=METSAKESKUS_ATTRIBUTION)


class QueryKeyHabitatsInput(AreaInput):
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
        description="Habitat type code (elinymparistokoodi), e.g. 618 = brook.",
    )
    habitat_type_label: CodeLabel | None = _label_field("habitat_type_code")
    habitat_subtype_code: str | None = Field(
        default=None,
        description="Additional code, e.g. 43 = important habitat under Forest Act section 10.",
    )
    habitat_subtype_label: CodeLabel | None = _label_field("habitat_subtype_code")
    cutting_restriction_code: str | None = Field(
        default=None, description="Cutting restriction code (hakkuun rajoitus), e.g. 9."
    )
    cutting_restriction_label: CodeLabel | None = _label_field("cutting_restriction_code")
    area_ha: float | None = Field(default=None, description="Patch area in hectares.")
    main_tree_species: str | None = Field(default=None, description="Dominant tree species code.")
    main_tree_species_label: CodeLabel | None = _label_field("main_tree_species")
    measurement_date: str | None = Field(
        default=None, description="Date the patch was surveyed (YYYY-MM-DD)."
    )
    distance_m: float | None = Field(default=None, description=DISTANCE_DESCRIPTION)
    centroid: DualCoordinate | None = Field(
        default=None, description="Representative centroid in both WGS84 and ETRS-TM35FIN."
    )


class QueryKeyHabitatsOutput(AreaResult):
    count: int
    truncated: bool
    habitats: list[KeyHabitat]
    attribution: str = Field(default=METSAKESKUS_ATTRIBUTION)


class QueryForestStandsOutput(AreaResult):
    count: int
    truncated: bool
    stands: list[ForestStandSummary]
    attribution: str = Field(default=METSAKESKUS_ATTRIBUTION)
