"""Handler for run_geo_operation_fi: fixed geometry operations, never user code."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import shapely
from shapely.geometry import mapping, shape
from shapely.geometry.base import BaseGeometry

from fi_geo_mcp.crs import assert_within_finland_point, get_transformer
from fi_geo_mcp.errors import FiGeoError, InvalidCoordinateError, ToolErrorResponse
from fi_geo_mcp.schemas.common import SupportedCRS
from fi_geo_mcp.schemas.geoprocessing import (
    MAX_INPUT_VERTICES,
    GeoJSONGeometry,
    RunGeoOperationInput,
    RunGeoOperationOutput,
)
from fi_geo_mcp.tools._common import parse_input

METRIC_CRS: SupportedCRS = "EPSG:3067"
_DECIMALS = {"EPSG:4326": 7, "EPSG:3067": 3}


def _flatten_positions(coords: Any, out: list[tuple[float, float]], max_vertices: int) -> None:
    if (
        isinstance(coords, list)
        and coords
        and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in coords)
    ):
        if len(coords) < 2:
            raise InvalidCoordinateError("A GeoJSON position needs at least x and y.")
        x, y = float(coords[0]), float(coords[1])
        if not (math.isfinite(x) and math.isfinite(y)):
            raise InvalidCoordinateError("Coordinates must be finite numbers.")
        out.append((x, y))
        if len(out) > max_vertices:
            raise InvalidCoordinateError(_too_many(max_vertices))
        return
    if not isinstance(coords, list):
        raise InvalidCoordinateError("GeoJSON coordinates must be nested arrays of numbers.")
    for child in coords:
        _flatten_positions(child, out, max_vertices)


def _too_many(max_vertices: int) -> str:
    return f"Too many vertices: the limit is {max_vertices} across all geometries."


def parse_geometry_metric(
    geom: GeoJSONGeometry,
    crs: SupportedCRS,
    counter: list[tuple[float, float]],
    max_vertices: int = MAX_INPUT_VERTICES,
) -> BaseGeometry:
    """Validate a GeoJSON geometry (finite, in Finland, vertex-capped) and return it in EPSG:3067.

    `counter` accumulates vertices across calls so the cap applies to a whole request.
    """
    positions: list[tuple[float, float]] = []
    _flatten_positions(geom.coordinates, positions, max_vertices)
    counter.extend(positions)
    if len(counter) > max_vertices:
        raise InvalidCoordinateError(_too_many(max_vertices))
    if not positions:
        raise InvalidCoordinateError("Geometry has no coordinates.")
    xs = [p[0] for p in positions]
    ys = [p[1] for p in positions]
    assert_within_finland_point(min(xs), min(ys), crs)
    assert_within_finland_point(max(xs), max(ys), crs)
    try:
        parsed = shape({"type": geom.type, "coordinates": geom.coordinates})
    except (ValueError, TypeError, IndexError, shapely.errors.ShapelyError) as exc:
        raise InvalidCoordinateError(f"Invalid {geom.type} geometry: {exc}") from exc
    return reproject(parsed, crs, METRIC_CRS)


def reproject(geom: BaseGeometry, source: SupportedCRS, target: SupportedCRS) -> BaseGeometry:
    if source == target:
        return geom
    transformer = get_transformer(source, target)
    return shapely.transform(geom, lambda xy: _stack(transformer.transform(xy[:, 0], xy[:, 1])))


def _stack(xy: tuple[Any, Any]) -> Any:
    return np.column_stack(xy)


def geometry_in_crs(geom: BaseGeometry, crs: SupportedCRS) -> BaseGeometry:
    """Reproject an EPSG:3067 geometry to `crs` and round to that CRS's output precision."""
    return shapely.set_precision(reproject(geom, METRIC_CRS, crs), 10 ** -_DECIMALS[crs])


def _from_metric(geom: BaseGeometry, crs: SupportedCRS) -> dict[str, Any]:
    return dict(mapping(geometry_in_crs(geom, crs)))


def _repair(geom: BaseGeometry, label: str, notes: list[str]) -> BaseGeometry:
    if geom.is_valid:
        return geom
    notes.append(f"{label} was invalid (e.g. self-intersecting) and was repaired with make_valid.")
    return shapely.make_valid(geom)


def run_operation(req: RunGeoOperationInput) -> RunGeoOperationOutput:
    notes: list[str] = []
    counter: list[tuple[float, float]] = []
    a = _repair(parse_geometry_metric(req.geometry, req.crs, counter), "geometry", notes)
    b = None
    if req.operation in ("distance", "intersection"):
        if req.geometry_b is None:
            raise FiGeoError(f"operation={req.operation} requires geometry_b.")
        b = _repair(parse_geometry_metric(req.geometry_b, req.crs, counter), "geometry_b", notes)
    out = RunGeoOperationOutput(operation=req.operation, crs=req.crs, notes=notes)
    if req.operation == "area":
        out.area_m2 = round(a.area, 1)
        out.area_ha = round(a.area / 10_000, 4)
        if a.area == 0:
            notes.append("Geometry has no area (not a polygon).")
    elif req.operation == "length":
        out.length_m = round(a.length, 1)
    elif req.operation == "distance":
        assert b is not None
        out.distance_m = round(a.distance(b), 1)
    elif req.operation == "buffer":
        if req.buffer_m is None:
            raise FiGeoError("operation=buffer requires buffer_m.")
        buffered = a.buffer(req.buffer_m, quad_segs=8)
        out.area_m2 = round(buffered.area, 1)
        out.area_ha = round(buffered.area / 10_000, 4)
        out.result_geometry = _from_metric(buffered, req.crs)
    else:
        assert b is not None
        overlap = a.intersection(b)
        out.intersects = not overlap.is_empty
        out.area_m2 = round(overlap.area, 1)
        out.area_ha = round(overlap.area / 10_000, 4)
        out.result_geometry = None if overlap.is_empty else _from_metric(overlap, req.crs)
    notes.append("Measurements are planar in ETRS-TM35FIN (EPSG:3067).")
    return out


async def handle_run_geo_operation_fi(
    payload: RunGeoOperationInput | dict,
) -> RunGeoOperationOutput | ToolErrorResponse:
    """Run one fixed geometry operation offline."""
    req = parse_input(RunGeoOperationInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        return run_operation(req)
    except FiGeoError as exc:
        return exc.to_response()
