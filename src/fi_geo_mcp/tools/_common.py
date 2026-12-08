"""Shared input-handling helpers for MCP tool handlers."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel, ValidationError

from fi_geo_mcp.area import SearchArea
from fi_geo_mcp.crs import assert_within_finland_bbox, to_dual_coordinate, transform_bbox
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.common import AreaInput, BBoxInput, ResultStatus, SearchAreaInfo


def parse_input[M: BaseModel](model: type[M], payload: M | dict[str, Any]) -> M | ToolErrorResponse:
    """Validate a raw payload against `model`, mapping the first error to INVALID_INPUT."""
    if isinstance(payload, model):
        return payload
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        return ToolErrorResponse(error="INVALID_INPUT", message=exc.errors()[0]["msg"])


def bbox_to_tm35fin(bbox: BBoxInput) -> tuple[float, float, float, float]:
    """Check a bbox lies in Finland and return it in EPSG:3067 (raises FiGeoError)."""
    assert_within_finland_bbox(bbox.min_x, bbox.min_y, bbox.max_x, bbox.max_y, bbox.crs)
    if bbox.crs == "EPSG:4326":
        return transform_bbox(
            bbox.min_x, bbox.min_y, bbox.max_x, bbox.max_y, "EPSG:4326", "EPSG:3067"
        )
    return (bbox.min_x, bbox.min_y, bbox.max_x, bbox.max_y)


def bbox_to_wgs84(bbox: BBoxInput) -> tuple[float, float, float, float]:
    """Check a bbox lies in Finland and return it in EPSG:4326 (raises FiGeoError)."""
    assert_within_finland_bbox(bbox.min_x, bbox.min_y, bbox.max_x, bbox.max_y, bbox.crs)
    if bbox.crs == "EPSG:3067":
        return transform_bbox(
            bbox.min_x, bbox.min_y, bbox.max_x, bbox.max_y, "EPSG:3067", "EPSG:4326"
        )
    return (bbox.min_x, bbox.min_y, bbox.max_x, bbox.max_y)


async def gather_layers(
    jobs: dict[str, Awaitable[Any]],
) -> tuple[dict[str, Any], dict[str, FiGeoError]]:
    """Run named layer queries concurrently; a failed layer is returned, not raised."""
    names = list(jobs)
    results = await asyncio.gather(*jobs.values(), return_exceptions=True)
    ok: dict[str, Any] = {}
    failed: dict[str, FiGeoError] = {}
    for name, result in zip(names, results, strict=True):
        if isinstance(result, FiGeoError):
            failed[name] = result
        elif isinstance(result, BaseException):
            raise result
        else:
            ok[name] = result
    return ok, failed


def layer_warnings(failed: dict[str, FiGeoError]) -> list[str]:
    return [f"{name}: {exc.code} - {exc.message}" for name, exc in failed.items()]


def search_area(req: AreaInput) -> SearchArea:
    """The searched area in EPSG:3067, checked to lie in Finland (raises FiGeoError)."""
    if req.bbox is None:  # resolve_area always sets it; keeps type checkers satisfied
        raise ValueError("AreaInput without a resolved bbox")
    bbox = bbox_to_tm35fin(req.bbox)
    around = req.around
    if around is not None and around.shape == "circle":
        return SearchArea(bbox=bbox, centre=around.centre_tm35fin(), radius_m=around.radius_m)
    return SearchArea(bbox=bbox)


def search_area_info(area: SearchArea) -> SearchAreaInfo:
    centre = (
        to_dual_coordinate(area.centre[0], area.centre[1], "EPSG:3067")
        if area.centre is not None
        else None
    )
    return SearchAreaInfo(
        shape="circle" if area.is_circle else "bbox",
        centre=centre,
        radius_m=area.radius_m,
        bbox_tm35fin=[round(v, 3) for v in area.bbox],
    )


@dataclass
class Assessment:
    """Inputs to an area result's status; `status()` and `limitations()` derive the rest."""

    area: SearchArea
    found: int
    truncated: bool = False
    limit: int | None = None
    failed: list[str] = field(default_factory=list)
    not_mapped: bool = False
    notes: list[str] = field(default_factory=list)
    none_found_note: str | None = None

    def status(self) -> ResultStatus:
        if self.failed:
            return "partial"
        if self.truncated:
            return "truncated"
        if self.not_mapped:
            return "not_mapped"
        return "found" if self.found else "none_found"

    def limitations(self) -> list[str]:
        out: list[str] = []
        if self.area.is_circle:
            out.append(
                f"Searched within {self.area.radius_m:g} m of the point: a feature counts if "
                "any part of it is that close."
            )
        else:
            out.append("Searched a rectangle: a feature counts if it overlaps the rectangle.")
        if self.failed:
            out.append(
                "Some layers failed (see warnings); for those, missing features are unknown, "
                "not absent."
            )
        if self.truncated:
            more = f" than the {self.limit} returned" if self.limit else " than were returned"
            out.append(
                f"More features match{more}. Narrow the area or raise limit before saying "
                "what is or is not there."
            )
        out.extend(self.notes)
        if self.status() == "none_found" and self.none_found_note:
            out.append(self.none_found_note)
        return out

    def fields(self) -> dict[str, Any]:
        """Keyword arguments for an AreaResult subclass."""
        return {
            "result_status": self.status(),
            "limitations": self.limitations(),
            "search_area": search_area_info(self.area),
        }
