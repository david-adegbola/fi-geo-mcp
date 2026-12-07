"""Finnish CRS transformations (EPSG:4326 <-> EPSG:3067) and bounds validation."""

from __future__ import annotations

import math
from functools import lru_cache

from pyproj import Transformer

from fi_geo_mcp.errors import InvalidCoordinateError, OutOfFinlandBoundsError
from fi_geo_mcp.schemas.common import DualCoordinate, SupportedCRS, TM35FINPoint, WGS84Point

# Finland spatial envelopes (with coastal/border buffer)
FINLAND_WGS84_BOUNDS = (19.0, 59.0, 32.0, 70.5)  # min_lon, min_lat, max_lon, max_lat
FINLAND_TM35FIN_BOUNDS = (
    50_000.0,
    6_580_000.0,
    760_000.0,
    7_800_000.0,
)  # min_e, min_n, max_e, max_n


@lru_cache(maxsize=8)
def get_transformer(source_crs: SupportedCRS, target_crs: SupportedCRS) -> Transformer:
    """Return a cached pyproj Transformer with explicit (x, y) / (lon, lat) axis order."""
    return Transformer.from_crs(source_crs, target_crs, always_xy=True)


def _round_coord(value: float, crs: SupportedCRS) -> float:
    decimals = 6 if crs == "EPSG:4326" else 3
    return round(value, decimals)


def validate_global_point(x: float, y: float, crs: SupportedCRS) -> None:
    """Reject non-finite or physically impossible coordinates."""
    if not (math.isfinite(x) and math.isfinite(y)):
        raise InvalidCoordinateError(
            "Coordinates must be finite numbers (NaN and Inf are not allowed)."
        )
    if crs == "EPSG:4326" and (not (-180.0 <= x <= 180.0) or not (-90.0 <= y <= 90.0)):
        raise InvalidCoordinateError(
            f"WGS84 coordinates out of valid global range: lon={x}, lat={y}. "
            "Expected lon in [-180, 180] and lat in [-90, 90]."
        )


def is_likely_swapped_wgs84(x: float, y: float) -> bool:
    """Detect likely (lat, lon) swap for Finland where lat ~ 59..71 and lon ~ 19..32."""
    return 59.0 <= x <= 71.0 and 19.0 <= y <= 32.0


def is_within_finland_point(x: float, y: float, crs: SupportedCRS) -> bool:
    """Return True if the point falls within Finland's spatial envelope."""
    if crs == "EPSG:4326":
        min_x, min_y, max_x, max_y = FINLAND_WGS84_BOUNDS
    else:
        min_x, min_y, max_x, max_y = FINLAND_TM35FIN_BOUNDS
    return min_x <= x <= max_x and min_y <= y <= max_y


def is_within_finland_bbox(
    min_x: float, min_y: float, max_x: float, max_y: float, crs: SupportedCRS
) -> bool:
    """Return True if all corners of the bbox fall within Finland's spatial envelope."""
    return is_within_finland_point(min_x, min_y, crs) and is_within_finland_point(max_x, max_y, crs)


def assert_within_finland_point(x: float, y: float, crs: SupportedCRS) -> None:
    """Validate global range and raise OutOfFinlandBoundsError if outside Finland."""
    validate_global_point(x, y, crs)
    if is_within_finland_point(x, y, crs):
        return
    hint = ""
    if crs == "EPSG:4326" and is_likely_swapped_wgs84(x, y):
        hint = (
            " Hint: x and y appear to be swapped — pass x=longitude (~19..32), "
            "y=latitude (~59..70.5)."
        )
    raise OutOfFinlandBoundsError(
        f"Coordinates ({x}, {y}) in {crs} are outside the Finland bounding envelope.{hint}",
        details={"crs": crs, "x": x, "y": y},
    )


def assert_within_finland_bbox(
    min_x: float, min_y: float, max_x: float, max_y: float, crs: SupportedCRS
) -> None:
    """Validate bbox corners and raise OutOfFinlandBoundsError if outside Finland."""
    validate_global_point(min_x, min_y, crs)
    validate_global_point(max_x, max_y, crs)
    if min_x >= max_x or min_y >= max_y:
        raise InvalidCoordinateError(
            "Invalid bounding box: min_x must be < max_x and min_y must be < max_y."
        )
    if not is_within_finland_bbox(min_x, min_y, max_x, max_y, crs):
        hint = ""
        if crs == "EPSG:4326" and is_likely_swapped_wgs84(min_x, min_y):
            hint = " Hint: bbox coordinates appear to have lon/lat swapped."
        raise OutOfFinlandBoundsError(
            f"Bounding box ({min_x}, {min_y}, {max_x}, {max_y}) in {crs} "
            f"extends outside Finland.{hint}",
            details={"crs": crs},
        )


def transform_point(
    x: float, y: float, source_crs: SupportedCRS, target_crs: SupportedCRS
) -> tuple[float, float]:
    """Transform a single (x, y) point between EPSG:4326 and EPSG:3067."""
    validate_global_point(x, y, source_crs)
    if source_crs == target_crs:
        return _round_coord(x, target_crs), _round_coord(y, target_crs)
    transformer = get_transformer(source_crs, target_crs)
    out_x, out_y = transformer.transform(x, y)
    if not (math.isfinite(out_x) and math.isfinite(out_y)):
        raise InvalidCoordinateError(
            f"Transformation of ({x}, {y}) from {source_crs} to {target_crs} "
            "produced non-finite output."
        )
    return _round_coord(out_x, target_crs), _round_coord(out_y, target_crs)


def transform_bbox(
    min_x: float,
    min_y: float,
    max_x: float,
    max_y: float,
    source_crs: SupportedCRS,
    target_crs: SupportedCRS,
) -> tuple[float, float, float, float]:
    """Transform a bounding box with densification (densify_pts=21) to enclose curved edges."""
    validate_global_point(min_x, min_y, source_crs)
    validate_global_point(max_x, max_y, source_crs)
    if min_x >= max_x or min_y >= max_y:
        raise InvalidCoordinateError(
            "Invalid bounding box: min_x must be < max_x and min_y must be < max_y."
        )
    if source_crs == target_crs:
        return (
            _round_coord(min_x, target_crs),
            _round_coord(min_y, target_crs),
            _round_coord(max_x, target_crs),
            _round_coord(max_y, target_crs),
        )
    transformer = get_transformer(source_crs, target_crs)
    out_min_x, out_min_y, out_max_x, out_max_y = transformer.transform_bounds(
        min_x, min_y, max_x, max_y, densify_pts=21
    )
    if not all(math.isfinite(v) for v in (out_min_x, out_min_y, out_max_x, out_max_y)):
        raise InvalidCoordinateError(
            f"Bounding box transformation from {source_crs} to {target_crs} "
            "produced non-finite output."
        )
    return (
        _round_coord(out_min_x, target_crs),
        _round_coord(out_min_y, target_crs),
        _round_coord(out_max_x, target_crs),
        _round_coord(out_max_y, target_crs),
    )


def to_dual_coordinate(x: float, y: float, crs: SupportedCRS) -> DualCoordinate:
    """Convert any supported point into a DualCoordinate with both WGS84 and ETRS-TM35FIN."""
    if crs == "EPSG:4326":
        lon, lat = _round_coord(x, "EPSG:4326"), _round_coord(y, "EPSG:4326")
        easting, northing = transform_point(x, y, "EPSG:4326", "EPSG:3067")
    else:
        easting, northing = _round_coord(x, "EPSG:3067"), _round_coord(y, "EPSG:3067")
        lon, lat = transform_point(x, y, "EPSG:3067", "EPSG:4326")
    return DualCoordinate(
        wgs84=WGS84Point(lon=lon, lat=lat),
        etrs_tm35fin=TM35FINPoint(easting=easting, northing=northing),
    )
