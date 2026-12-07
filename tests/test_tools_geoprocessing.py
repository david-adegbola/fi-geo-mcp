"""Tests for run_geo_operation_fi (offline, fixed-set geometry operations)."""

from __future__ import annotations

import pytest

from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.schemas.geoprocessing import RunGeoOperationOutput
from fi_geo_mcp.tools.geoprocessing import handle_run_geo_operation_fi


def _square(x0: float, y0: float, size: float = 100) -> dict:
    ring = [[x0, y0], [x0 + size, y0], [x0 + size, y0 + size], [x0, y0 + size], [x0, y0]]
    return {"type": "Polygon", "coordinates": [ring]}


SQUARE_3067 = _square(430000, 6900000)
SHIFTED_3067 = _square(430050, 6900000)


async def _run(**payload: object) -> RunGeoOperationOutput:
    result = await handle_run_geo_operation_fi(payload)
    assert isinstance(result, RunGeoOperationOutput), result
    return result


async def test_area_and_length_in_tm35fin() -> None:
    area = await _run(operation="area", geometry=SQUARE_3067, crs="EPSG:3067")
    assert area.area_m2 == 10_000.0 and area.area_ha == 1.0
    length = await _run(operation="length", geometry=SQUARE_3067, crs="EPSG:3067")
    assert length.length_m == 400.0


async def test_intersection_returns_overlap_geometry() -> None:
    out = await _run(
        operation="intersection", geometry=SQUARE_3067, geometry_b=SHIFTED_3067, crs="EPSG:3067"
    )
    assert out.intersects is True
    assert out.area_m2 == 5_000.0
    assert out.result_geometry is not None and out.result_geometry["type"] == "Polygon"


async def test_distance_between_wgs84_points_is_metric() -> None:
    a = {"type": "Point", "coordinates": [25.0, 62.0]}
    b = {"type": "Point", "coordinates": [25.0, 62.01]}
    out = await _run(operation="distance", geometry=a, geometry_b=b)
    assert out.distance_m == pytest.approx(1113, abs=5)


async def test_buffer_point_returns_wgs84_polygon() -> None:
    point = {"type": "Point", "coordinates": [25.0, 62.0]}
    out = await _run(operation="buffer", geometry=point, buffer_m=100)
    assert out.area_m2 == pytest.approx(31_214, rel=0.01)  # pi*r^2 with 8 segments/quadrant
    assert out.result_geometry is not None
    lon, lat = out.result_geometry["coordinates"][0][0]
    assert 24.99 < lon < 25.01 and 61.99 < lat < 62.01


async def test_invalid_polygon_is_repaired_and_noted() -> None:
    x, y = 430000, 6900000
    ring = [[x, y], [x + 100, y + 100], [x + 100, y], [x, y + 100], [x, y]]
    bowtie = {"type": "Polygon", "coordinates": [ring]}
    out = await _run(operation="area", geometry=bowtie, crs="EPSG:3067")
    assert out.area_m2 == 5_000.0
    assert any("repaired" in n for n in out.notes)


@pytest.mark.parametrize(
    ("payload", "code"),
    [
        ({"operation": "distance", "geometry": SQUARE_3067, "crs": "EPSG:3067"}, "INVALID_INPUT"),
        ({"operation": "buffer", "geometry": SQUARE_3067, "crs": "EPSG:3067"}, "INVALID_INPUT"),
        (
            {"operation": "area", "geometry": {"type": "Point", "coordinates": [2.35, 48.85]}},
            "OUT_OF_FINLAND_BOUNDS",
        ),
        (
            {
                "operation": "length",
                "geometry": {"type": "LineString", "coordinates": [[25.0, 62.0]] * 5001},
            },
            "INVALID_COORDINATES",
        ),
        (
            {"operation": "area", "geometry": {"type": "Polygon", "coordinates": "x"}},
            "INVALID_INPUT",
        ),
        (
            {"operation": "eval", "geometry": SQUARE_3067},
            "INVALID_INPUT",
        ),
    ],
)
async def test_rejects_bad_requests(payload: dict, code: str) -> None:
    result = await handle_run_geo_operation_fi(payload)
    assert isinstance(result, ToolErrorResponse)
    assert result.error == code
