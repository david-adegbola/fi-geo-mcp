"""Schemas for search_datasets_fi (avoindata.suomi.fi open data catalogue)."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator

from fi_geo_mcp.schemas.common import NetworkOutput
from fi_geo_mcp.schemas.geocoding import SupportedLang

AVOINDATA_ATTRIBUTION = (
    "Dataset metadata from the Finnish open data portal avoindata.suomi.fi (Digital and "
    "Population Data Services Agency). Each dataset's own license applies to its data."
)


class SearchDatasetsInput(BaseModel):
    query: str = Field(
        ...,
        min_length=2,
        max_length=200,
        description="Search words, e.g. 'metsävara', 'pohjavesi', 'groundwater'.",
    )
    lang: SupportedLang = Field(
        default="fi",
        description="Preferred language for titles and publisher names ('fi', 'sv', 'en').",
    )
    limit: int = Field(
        default=10, ge=1, le=25, description="Maximum number of datasets (1-25, default 10)."
    )

    @field_validator("query")
    @classmethod
    def strip_query(cls, value: str) -> str:
        stripped = value.strip()
        if len(stripped) < 2:
            raise ValueError("query must contain at least 2 non-whitespace characters.")
        return stripped


class DatasetSummary(BaseModel):
    dataset_id: str = Field(..., description="Catalogue dataset name (slug).")
    title: str = Field(..., description="Dataset title in the preferred language if available.")
    publisher: str | None = Field(default=None, description="Publishing organisation.")
    license: str | None = Field(default=None, description="Dataset license as published.")
    formats: list[str] = Field(default_factory=list, description="Distinct resource formats.")
    modified: str | None = Field(default=None, description="Metadata last modified (YYYY-MM-DD).")
    description: str | None = Field(
        default=None, description="Start of the dataset description (max 300 characters)."
    )
    landing_url: str = Field(..., description="Dataset page on avoindata.suomi.fi.")
    resource_urls: list[str] = Field(
        default_factory=list, description="Up to 5 resource or API URLs listed by the publisher."
    )


class SearchDatasetsOutput(NetworkOutput):
    query: str
    total_matches: int = Field(..., description="Total datasets matching the query.")
    count: int
    datasets: list[DatasetSummary]
    attribution: str = Field(default=AVOINDATA_ATTRIBUTION)
