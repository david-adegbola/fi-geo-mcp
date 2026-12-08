"""Handler for get_terrain_fi (NLS 2 m elevation model: point and area summaries)."""

from __future__ import annotations

import math

import numpy as np

from fi_geo_mcp.clients.nls import ELEVATION_NATIVE_CELL_M, AsciiGrid, NLSClient
from fi_geo_mcp.crs import assert_within_finland_point, to_dual_coordinate, transform_point
from fi_geo_mcp.errors import FiGeoError, InvalidInputError, ToolErrorResponse
from fi_geo_mcp.schemas.common import DualCoordinate
from fi_geo_mcp.schemas.terrain import (
    MAX_TERRAIN_GRID_CELLS,
    MAX_TERRAIN_SIDE_M,
    POINT_WINDOW_M,
    AreaTerrain,
    AspectDirection,
    GetTerrainInput,
    GetTerrainOutput,
    PointTerrain,
)
from fi_geo_mcp.tools._common import bbox_to_tm35fin, parse_input

CELL_SIZES = (2, 4, 8, 16, 32, 64)  # power-of-two scale factors give clean WCS values
FLAT_DEG = 2.0
SLOPE_CLASSES = (
    ("flat", 0.0, 2.0),
    ("gentle", 2.0, 5.0),
    ("moderate", 5.0, 15.0),
    ("steep", 15.0, 30.0),
    ("very_steep", 30.0, 90.1),
)
DIRECTIONS: tuple[AspectDirection, ...] = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")


def _snap(
    min_e: float, min_n: float, max_e: float, max_n: float, cell: int
) -> tuple[float, float, float, float]:
    return (
        math.floor(min_e / cell) * cell,
        math.floor(min_n / cell) * cell,
        math.ceil(max_e / cell) * cell,
        math.ceil(max_n / cell) * cell,
    )


def _array(grid: AsciiGrid) -> np.ndarray:
    return np.array([[np.nan if v is None else v for v in row] for row in grid.rows], dtype=float)


def _direction(aspect: float) -> AspectDirection:
    return DIRECTIONS[int(((aspect + 22.5) % 360) // 45)]


def _aspect(dzdx: np.ndarray | float, dzdy: np.ndarray | float) -> np.ndarray | float:
    """Downslope azimuth, degrees clockwise from grid north, for an east/north gradient."""
    return (np.degrees(np.arctan2(-np.asarray(dzdx), -np.asarray(dzdy))) + 360.0) % 360.0


def _cell_centres(grid: AsciiGrid) -> tuple[np.ndarray, np.ndarray]:
    xs = grid.xll + (np.arange(grid.ncols) + 0.5) * grid.cell
    top = grid.yll + grid.nrows * grid.cell
    ys = top - (np.arange(grid.nrows) + 0.5) * grid.cell
    return np.meshgrid(xs, ys)


def _interpolate(z: np.ndarray, grid: AsciiGrid, e: float, n: float) -> float | None:
    top = grid.yll + grid.nrows * grid.cell
    fc = (e - grid.xll) / grid.cell - 0.5
    fr = (top - n) / grid.cell - 0.5
    c0 = min(max(int(math.floor(fc)), 0), grid.ncols - 2)
    r0 = min(max(int(math.floor(fr)), 0), grid.nrows - 2)
    if grid.ncols < 2 or grid.nrows < 2:
        return None
    tx, ty = min(max(fc - c0, 0.0), 1.0), min(max(fr - r0, 0.0), 1.0)
    quad = z[r0 : r0 + 2, c0 : c0 + 2]
    if np.isnan(quad).any():
        nearest = z[min(max(round(fr), 0), grid.nrows - 1), min(max(round(fc), 0), grid.ncols - 1)]
        return None if np.isnan(nearest) else float(nearest)
    top_row = quad[0, 0] * (1 - tx) + quad[0, 1] * tx
    bottom_row = quad[1, 0] * (1 - tx) + quad[1, 1] * tx
    return float(top_row * (1 - ty) + bottom_row * ty)


def point_terrain(grid: AsciiGrid, e: float, n: float, coordinates: DualCoordinate) -> PointTerrain:
    z = _array(grid)
    xs, ys = _cell_centres(grid)
    valid = np.isfinite(z)
    result = PointTerrain(coordinates=coordinates)
    if valid.sum() < 3:
        return result
    elevation = _interpolate(z, grid, e, n)
    a_matrix = np.column_stack([xs[valid] - e, ys[valid] - n, np.ones(int(valid.sum()))])
    (dzdx, dzdy, _), *_ = np.linalg.lstsq(a_matrix, z[valid], rcond=None)
    slope = math.degrees(math.atan(math.hypot(dzdx, dzdy)))
    aspect = float(_aspect(dzdx, dzdy))
    flat = slope < FLAT_DEG / 2
    result.elevation_m = round(elevation, 2) if elevation is not None else None
    result.slope_deg = round(slope, 1)
    result.aspect_deg = None if flat else round(aspect)
    result.aspect_direction = "flat" if flat else _direction(aspect)
    result.local_min_m = round(float(np.nanmin(z)), 2)
    result.local_max_m = round(float(np.nanmax(z)), 2)
    return result


def area_terrain(grid: AsciiGrid, bbox: tuple[float, float, float, float]) -> AreaTerrain:
    z = _array(grid)
    valid = np.isfinite(z)
    cell = int(grid.cell)
    area = AreaTerrain(
        bbox_tm35fin=bbox,
        resolution_m=cell,
        cell_count=int(z.size),
        valid_fraction=round(float(valid.mean()), 3) if z.size else 0.0,
    )
    if not valid.any():
        return area
    xs, ys = _cell_centres(grid)
    filled_low = np.where(valid, z, np.inf)
    filled_high = np.where(valid, z, -np.inf)
    low = np.unravel_index(int(np.argmin(filled_low)), z.shape)
    high = np.unravel_index(int(np.argmax(filled_high)), z.shape)
    area.elevation_min_m = round(float(z[low]), 2)
    area.elevation_max_m = round(float(z[high]), 2)
    area.elevation_mean_m = round(float(np.nanmean(z)), 2)
    area.relief_m = round(area.elevation_max_m - area.elevation_min_m, 2)
    area.lowest_point = to_dual_coordinate(float(xs[low]), float(ys[low]), "EPSG:3067")
    area.highest_point = to_dual_coordinate(float(xs[high]), float(ys[high]), "EPSG:3067")
    if z.shape[0] < 3 or z.shape[1] < 3:
        return area
    # Horn's method; row 0 is north.
    a, b, c = z[:-2, :-2], z[:-2, 1:-1], z[:-2, 2:]
    d, f = z[1:-1, :-2], z[1:-1, 2:]
    g, h, i = z[2:, :-2], z[2:, 1:-1], z[2:, 2:]
    dzdx = ((c + 2 * f + i) - (a + 2 * d + g)) / (8 * cell)
    dzdy = ((a + 2 * b + c) - (g + 2 * h + i)) / (8 * cell)
    slope = np.degrees(np.arctan(np.hypot(dzdx, dzdy)))
    ok = np.isfinite(slope)
    if not ok.any():
        return area
    s = slope[ok]
    area.slope_mean_deg = round(float(s.mean()), 1)
    area.slope_p90_deg = round(float(np.percentile(s, 90)), 1)
    area.slope_max_deg = round(float(s.max()), 1)
    area.slope_classes = {
        name: round(float(((s >= lo) & (s < hi)).mean()), 3) for name, lo, hi in SLOPE_CLASSES
    }
    sloped = ok & (slope >= FLAT_DEG)
    if sloped.any():
        aspects = np.asarray(_aspect(dzdx[sloped], dzdy[sloped]))
        sectors = (((aspects + 22.5) % 360) // 45).astype(int)
        counts = np.bincount(sectors, minlength=8)
        area.aspect_shares = {
            name: round(float(count / sectors.size), 3)
            for name, count in zip(DIRECTIONS, counts, strict=True)
        }
    return area


def choose_cell_size(width_m: float, height_m: float) -> int:
    for cell in CELL_SIZES:
        if math.ceil(max(width_m, height_m) / cell) <= MAX_TERRAIN_GRID_CELLS:
            return cell
    return CELL_SIZES[-1]


async def handle_get_terrain_fi(
    payload: GetTerrainInput | dict,
    *,
    client: NLSClient,
    secret_value: str | None = None,
    api_key_override: str | None = None,
    allow_env_fallback: bool = True,
) -> GetTerrainOutput | ToolErrorResponse:
    """Summarise elevation, slope and aspect at a point or over a capped bbox."""
    req = parse_input(GetTerrainInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    active_secret = api_key_override or (secret_value if allow_env_fallback else None)
    notes = ["Heights are in the N2000 system from the NLS laser-scanned 2 m elevation model."]
    try:
        if req.bbox is None:
            x, y = float(req.x or 0.0), float(req.y or 0.0)  # both set: model validator
            assert_within_finland_point(x, y, req.crs)
            e, n = transform_point(x, y, req.crs, "EPSG:3067")
            half = POINT_WINDOW_M / 2
            bbox = _snap(e - half, n - half, e + half, n + half, ELEVATION_NATIVE_CELL_M)
            grid = await client.elevation_grid(
                bbox_tm35fin=bbox,
                cell_size=ELEVATION_NATIVE_CELL_M,
                api_key_override=api_key_override,
                allow_env_fallback=allow_env_fallback,
            )
            point = point_terrain(grid, e, n, to_dual_coordinate(x, y, req.crs))
            if point.elevation_m is None:
                notes.append("No elevation data at this point (e.g. sea or outside coverage).")
            return GetTerrainOutput(mode="point", point=point, notes=notes)

        min_e, min_n, max_e, max_n = bbox_to_tm35fin(req.bbox)
        width, height = max_e - min_e, max_n - min_n
        if max(width, height) > MAX_TERRAIN_SIDE_M:
            raise InvalidInputError(
                f"bbox is {width / 1000:.1f} x {height / 1000:.1f} km; each side is limited "
                f"to {MAX_TERRAIN_SIDE_M // 1000} km."
            )
        cell = choose_cell_size(width, height)
        bbox = _snap(min_e, min_n, max_e, max_n, cell)
        grid = await client.elevation_grid(
            bbox_tm35fin=bbox,
            cell_size=cell,
            api_key_override=api_key_override,
            allow_env_fallback=allow_env_fallback,
        )
    except FiGeoError as exc:
        return exc.to_response(active_secret)
    area = area_terrain(grid, bbox)
    if cell > ELEVATION_NATIVE_CELL_M:
        notes.append(
            f"Summarised on a {cell} m grid (at most {MAX_TERRAIN_GRID_CELLS} cells a side); "
            "slopes over short distances are smoothed. Use a smaller bbox for 2 m detail."
        )
    if area.valid_fraction < 1:
        notes.append("Some cells have no elevation data (sea or outside coverage).")
    return GetTerrainOutput(mode="area", area=area, notes=notes)
