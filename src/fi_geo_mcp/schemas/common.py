"""Shared spatial Pydantic schemas (coordinates, bounding boxes, CRS enums)."""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, Field, model_validator

SupportedCRS = Literal["EPSG:4326", "EPSG:3067"]


class WGS84Point(BaseModel):
    lon: float = Field(..., description="Longitude in decimal degrees (WGS84, EPSG:4326).")
    lat: float = Field(..., description="Latitude in decimal degrees (WGS84, EPSG:4326).")


class TM35FINPoint(BaseModel):
    easting: float = Field(..., description="Easting (E) in meters (ETRS-TM35FIN, EPSG:3067).")
    northing: float = Field(..., description="Northing (N) in meters (ETRS-TM35FIN, EPSG:3067).")


class DualCoordinate(BaseModel):
    wgs84: WGS84Point
    etrs_tm35fin: TM35FINPoint


class NoInput(BaseModel):
    """Input model for tools that take no arguments."""


class BBoxInput(BaseModel):
    min_x: float = Field(..., description="Minimum X (lon for EPSG:4326, easting for EPSG:3067).")
    min_y: float = Field(..., description="Minimum Y (lat for EPSG:4326, northing for EPSG:3067).")
    max_x: float = Field(..., description="Maximum X (lon for EPSG:4326, easting for EPSG:3067).")
    max_y: float = Field(..., description="Maximum Y (lat for EPSG:4326, northing for EPSG:3067).")
    crs: SupportedCRS = Field(default="EPSG:4326", description="CRS of the bounding box.")

    @model_validator(mode="after")
    def validate_bbox_values(self) -> BBoxInput:
        vals = (self.min_x, self.min_y, self.max_x, self.max_y)
        if not all(math.isfinite(v) for v in vals):
            raise ValueError("Bounding box coordinates must be finite numbers.")
        if self.min_x >= self.max_x:
            raise ValueError("min_x must be strictly less than max_x.")
        if self.min_y >= self.max_y:
            raise ValueError("min_y must be strictly less than max_y.")
        return self


class AroundPoint(BaseModel):
    """A point and radius, used instead of a bbox."""

    x: float = Field(..., description="Longitude (EPSG:4326) or easting in metres (EPSG:3067).")
    y: float = Field(..., description="Latitude (EPSG:4326) or northing in metres (EPSG:3067).")
    crs: SupportedCRS = Field(default="EPSG:4326", description="CRS of the point.")
    radius_m: float = Field(
        default=500,
        gt=0,
        le=5000,
        description=(
            "Search radius in metres (default 500, max 5000). A feature is included when any "
            "part of it lies within this distance of the point."
        ),
    )
    shape: Literal["circle", "square"] = Field(
        default="circle",
        description=(
            "circle (default): only features within radius_m of the point, each with its "
            "distance_m. square: the square centre +/- radius_m, which reaches about 1.41 x "
            "radius_m at the corners (the behaviour before version 1.5)."
        ),
    )

    def centre_tm35fin(self) -> tuple[float, float]:
        """The point in EPSG:3067 (raises ValueError for non-finite or out-of-range input)."""
        if not (math.isfinite(self.x) and math.isfinite(self.y)):
            raise ValueError("around.x and around.y must be finite numbers.")
        if self.crs == "EPSG:3067":
            return self.x, self.y
        if not (-180 <= self.x <= 180 and -90 <= self.y <= 90):
            raise ValueError("around is outside valid WGS84 ranges; give x=longitude, y=latitude.")
        from fi_geo_mcp.crs import get_transformer  # local import: crs imports this module

        east, north = get_transformer("EPSG:4326", "EPSG:3067").transform(self.x, self.y)
        return float(east), float(north)

    def to_bbox(self) -> BBoxInput:
        """Return the square bbox (EPSG:3067) centred on the point: the query envelope."""
        east, north = self.centre_tm35fin()
        r = self.radius_m
        return BBoxInput(
            min_x=east - r, min_y=north - r, max_x=east + r, max_y=north + r, crs="EPSG:3067"
        )


class AreaInput(BaseModel):
    """Base for tools that search an area: give a bbox, or a point with a radius."""

    bbox: BBoxInput | None = Field(
        default=None,
        description=(
            "Bounding box within Finland (EPSG:4326 or EPSG:3067). Keep it small (under "
            "about 5 km a side). Give this or 'around', not both."
        ),
    )
    around: AroundPoint | None = Field(
        default=None,
        description=(
            'A point and radius instead of a bbox, e.g. {"x": 24.95, "y": 60.17, '
            "\"radius_m\": 500} in WGS84 (lon, lat). Give this or 'bbox', not both."
        ),
    )

    @model_validator(mode="after")
    def resolve_area(self) -> AreaInput:
        if (self.bbox is None) == (self.around is None):
            raise ValueError("Provide exactly one of 'bbox' or 'around'.")
        if self.around is not None:
            self.bbox = self.around.to_bbox()
        return self


class UpstreamRequest(BaseModel):
    source_id: str | None = Field(
        default=None, description="Source id in the fi-geo://sources catalogue."
    )
    operation: str = Field(..., description="Internal operation name, e.g. gtk_soil.")
    method: str = Field(..., description="HTTP method.")
    url: str = Field(..., description="Full request URL with query string; never contains keys.")
    status: int = Field(..., description="HTTP status of the upstream response.")
    count: int = Field(default=1, description="How many identical requests were made.")


class Provenance(BaseModel):
    server_version: str = Field(..., description="fi-geo-mcp version that produced the result.")
    retrieved_at: str = Field(..., description="UTC time the tool call started (ISO 8601).")
    sources: list[str] = Field(
        default_factory=list, description="Source ids used; see fi-geo://sources."
    )
    request_count: int = Field(default=0, description="Upstream HTTP requests made.")
    requests: list[UpstreamRequest] | None = Field(
        default=None,
        description="Each upstream request (URL, status); only with response_format='detailed'.",
    )


class NetworkOutput(BaseModel):
    """Base for results of tools that query upstream services."""

    provenance: Provenance | None = Field(
        default=None,
        description=(
            "How this result was obtained: server version, retrieval time, and the upstream "
            "requests made. Use it to cite or repeat the query."
        ),
    )


ResultStatus = Literal["found", "none_found", "not_mapped", "partial", "truncated"]

RESULT_STATUS_DESCRIPTION = (
    "What the result establishes. found: matching features are listed. none_found: the "
    "source covers this area and has nothing matching here. not_mapped: the source does not "
    "map this area (or part of it), so missing features are unknown, not absent. partial: "
    "some layers failed (see warnings), so the result is incomplete. truncated: more "
    "features match than were returned. Read 'limitations' before drawing conclusions."
)

DISTANCE_DESCRIPTION = (
    "Distance in metres from the 'around' point to the nearest part of the feature (0 when "
    "the point lies inside it). Null for bbox searches or when the geometry is unavailable."
)


class SearchAreaInfo(BaseModel):
    """The area that was actually searched."""

    shape: Literal["circle", "bbox"] = Field(
        ..., description="circle for around with shape=circle; bbox otherwise."
    )
    centre: DualCoordinate | None = Field(default=None, description="Circle centre.")
    radius_m: float | None = Field(
        default=None, description="Circle radius in metres, including any buffer."
    )
    bbox_tm35fin: list[float] = Field(
        ...,
        description=(
            "Envelope sent to the upstream services, EPSG:3067 [min_e, min_n, max_e, max_n]."
        ),
    )


class AreaResult(NetworkOutput):
    """Base for results of area tools: what was searched and what the result establishes."""

    result_status: ResultStatus = Field(..., description=RESULT_STATUS_DESCRIPTION)
    limitations: list[str] = Field(
        default_factory=list,
        description=(
            "Plain statements of what this result does not establish (coverage gaps, "
            "truncation, failed layers, how the area was searched)."
        ),
    )
    search_area: SearchAreaInfo | None = Field(
        default=None, description="The area that was actually searched."
    )
