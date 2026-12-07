"""Schemas for render_map_fi and export_fi (offline output of tool results)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from fi_geo_mcp.schemas.common import SupportedCRS
from fi_geo_mcp.schemas.geoprocessing import GeoJSONGeometry

MAX_OUTPUT_FEATURES = 500
MAX_OUTPUT_VERTICES = 20_000
MAX_OUTPUT_CHARS = 2 * 1024 * 1024

ExportFormat = Literal["geojson", "csv"]


class GeoJSONFeature(BaseModel):
    type: Literal["Feature"] = "Feature"
    geometry: GeoJSONGeometry
    properties: dict[str, Any] | None = Field(
        default=None, description="Feature attributes, e.g. name, category, area_ha."
    )


_FEATURES_DESCRIPTION = (
    f"GeoJSON features in Finland (1-{MAX_OUTPUT_FEATURES}, at most {MAX_OUTPUT_VERTICES} "
    "vertices in total), e.g. built from other tools' results."
)


class RenderMapInput(BaseModel):
    features: list[GeoJSONFeature] = Field(
        ..., min_length=1, max_length=MAX_OUTPUT_FEATURES, description=_FEATURES_DESCRIPTION
    )
    crs: SupportedCRS = Field(default="EPSG:4326", description="CRS of the input features.")
    title: str | None = Field(default=None, max_length=120, description="Optional map title.")
    label_property: str = Field(
        default="name",
        max_length=64,
        description="Feature property used as the on-map label (default name).",
    )
    attributions: list[str] | None = Field(
        default=None,
        max_length=6,
        description=(
            "Data attributions printed on the map; pass the `attribution` text of every tool "
            "whose results are drawn (CC BY 4.0 requires it)."
        ),
    )
    width: int = Field(default=800, ge=200, le=1600, description="Image width in pixels.")


class RenderMapOutput(BaseModel):
    mime_type: Literal["image/svg+xml"] = "image/svg+xml"
    svg: str = Field(..., description="Standalone SVG document (EPSG:3067 projection).")
    width: int
    height: int
    feature_count: int
    bbox_tm35fin: list[float] = Field(..., description="Drawn extent [min_e, min_n, max_e, max_n].")
    notes: list[str] = Field(default_factory=list)


class ExportInput(BaseModel):
    features: list[GeoJSONFeature] = Field(
        ..., min_length=1, max_length=MAX_OUTPUT_FEATURES, description=_FEATURES_DESCRIPTION
    )
    crs: SupportedCRS = Field(default="EPSG:4326", description="CRS of the input features.")
    format: ExportFormat = Field(
        default="geojson",
        description="geojson (RFC 7946 FeatureCollection) or csv (properties + geometry_wkt).",
    )
    output_crs: SupportedCRS = Field(
        default="EPSG:4326",
        description="CRS of the exported coordinates (RFC 7946 GeoJSON expects EPSG:4326).",
    )
    filename: str = Field(
        default="fi-geo-export",
        pattern=r"^[A-Za-z0-9._-]{1,64}$",
        description="File name stem (letters, digits, dot, dash, underscore).",
    )


class ExportOutput(BaseModel):
    format: ExportFormat
    mime_type: str
    filename: str
    output_crs: SupportedCRS
    feature_count: int
    content: str = Field(..., description="The exported file content as text.")
    notes: list[str] = Field(default_factory=list)
