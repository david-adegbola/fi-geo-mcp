"""Unit tests for Finnish CRS transformations (EPSG:4326 <-> EPSG:3067) and bounds validation."""

from __future__ import annotations

import math

import pytest

from fi_geo_mcp.crs import (
    assert_within_finland_point,
    to_dual_coordinate,
    transform_bbox,
    transform_point,
)
from fi_geo_mcp.errors import InvalidCoordinateError, OutOfFinlandBoundsError, ToolErrorResponse
from fi_geo_mcp.schemas.crs import TransformCoordinatesOutput
from fi_geo_mcp.tools.crs import handle_transform_coordinates

# Finnish reference points (WGS84 lon/lat and ETRS-TM35FIN E/N)
FINNISH_REFERENCE_CITIES = [
    ("Helsinki", 24.952548, 60.169520, 386_394.843, 6_672_051.648),
    ("Joensuu", 29.763600, 62.601000, 641_858.777, 6_944_173.334),
    ("Turku", 22.278300, 60.452400, 240_389.684, 6_711_109.468),
    ("Vaasa", 21.616500, 63.095100, 228_435.819, 7_007_573.986),
    ("Rovaniemi", 25.729400, 66.503900, 443_475.103, 7_376_652.829),
]


@pytest.mark.parametrize(
    ("city", "lon", "lat", "expected_e", "expected_n"),
    FINNISH_REFERENCE_CITIES,
)
def test_reference_cities_forward_and_roundtrip(
    city: str, lon: float, lat: float, expected_e: float, expected_n: float
) -> None:
    easting, northing = transform_point(lon, lat, "EPSG:4326", "EPSG:3067")
    assert abs(easting - expected_e) < 0.01, f"{city} easting drifted unexpectedly"
    assert abs(northing - expected_n) < 0.01, f"{city} northing drifted unexpectedly"

    lon_back, lat_back = transform_point(easting, northing, "EPSG:3067", "EPSG:4326")
    assert abs(lon_back - lon) < 1e-5, f"{city} lon round-trip error too large"
    assert abs(lat_back - lat) < 1e-5, f"{city} lat round-trip error too large"

    e_back, n_back = transform_point(lon_back, lat_back, "EPSG:4326", "EPSG:3067")
    assert abs(e_back - easting) < 0.15, f"{city} secondary round-trip easting drift"
    assert abs(n_back - northing) < 0.15, f"{city} secondary round-trip northing drift"


def test_to_dual_coordinate_both_directions() -> None:
    dual_from_wgs = to_dual_coordinate(24.952548, 60.169520, "EPSG:4326")
    dual_from_tm35 = to_dual_coordinate(
        dual_from_wgs.etrs_tm35fin.easting,
        dual_from_wgs.etrs_tm35fin.northing,
        "EPSG:3067",
    )
    assert abs(dual_from_tm35.wgs84.lon - dual_from_wgs.wgs84.lon) <= 1e-6
    assert abs(dual_from_tm35.wgs84.lat - dual_from_wgs.wgs84.lat) <= 1e-6


def test_bbox_densification_encloses_original_corners() -> None:
    wgs_bbox = (19.5, 59.5, 31.5, 70.1)
    tm35_bbox = transform_bbox(*wgs_bbox, "EPSG:4326", "EPSG:3067")
    back_bbox = transform_bbox(*tm35_bbox, "EPSG:3067", "EPSG:4326")
    assert back_bbox[0] <= wgs_bbox[0]
    assert back_bbox[1] <= wgs_bbox[1]
    assert back_bbox[2] >= wgs_bbox[2]
    assert back_bbox[3] >= wgs_bbox[3]


def test_tool_same_crs_identity_warns() -> None:
    result = handle_transform_coordinates(
        {
            "source_crs": "EPSG:3067",
            "target_crs": "EPSG:3067",
            "point": {"x": 386393.1234, "y": 6672320.5678},
        }
    )
    assert isinstance(result, TransformCoordinatesOutput)
    assert result.within_finland_bounds is True
    assert result.point is not None
    assert result.point.x == 386393.123
    assert result.point.y == 6672320.568
    assert any("identical" in w for w in result.warnings)


def test_tool_outside_finland_transforms_with_warning() -> None:
    result = handle_transform_coordinates(
        {
            "source_crs": "EPSG:4326",
            "target_crs": "EPSG:3067",
            "point": {"x": -0.1276, "y": 51.5072},
        }
    )
    assert isinstance(result, TransformCoordinatesOutput)
    assert result.within_finland_bounds is False
    assert result.point is not None
    assert any("outside Finland" in w for w in result.warnings)


def test_tool_swapped_lat_lon_hint() -> None:
    result = handle_transform_coordinates(
        {
            "source_crs": "EPSG:4326",
            "target_crs": "EPSG:3067",
            "point": {"x": 60.1695, "y": 24.9525},
        }
    )
    assert isinstance(result, TransformCoordinatesOutput)
    assert result.within_finland_bounds is False
    assert any("swapped" in w.lower() for w in result.warnings)


def test_assert_within_finland_rejects_swapped_axes() -> None:
    with pytest.raises(OutOfFinlandBoundsError) as exc_info:
        assert_within_finland_point(60.1695, 24.9525, "EPSG:4326")
    assert "swapped" in exc_info.value.message.lower()


@pytest.mark.parametrize(
    ("x", "y"),
    [
        (200.0, 60.0),
        (25.0, 95.0),
        (math.nan, 60.0),
        (25.0, math.inf),
    ],
)
def test_impossible_wgs84_coordinates_rejected(x: float, y: float) -> None:
    with pytest.raises(InvalidCoordinateError):
        transform_point(x, y, "EPSG:4326", "EPSG:3067")


def test_tool_rejects_both_point_and_bbox() -> None:
    result = handle_transform_coordinates(
        {
            "source_crs": "EPSG:4326",
            "target_crs": "EPSG:3067",
            "point": {"x": 24.95, "y": 60.17},
            "bbox": {"min_x": 24.0, "min_y": 60.0, "max_x": 25.0, "max_y": 61.0},
        }
    )
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "INVALID_INPUT"


def test_tool_rejects_neither_point_nor_bbox() -> None:
    result = handle_transform_coordinates(
        {
            "source_crs": "EPSG:4326",
            "target_crs": "EPSG:3067",
        }
    )
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "INVALID_INPUT"


def test_tool_rejects_inverted_bbox() -> None:
    result = handle_transform_coordinates(
        {
            "source_crs": "EPSG:4326",
            "target_crs": "EPSG:3067",
            "bbox": {"min_x": 26.0, "min_y": 60.0, "max_x": 24.0, "max_y": 61.0},
        }
    )
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "INVALID_INPUT"


def test_tool_bbox_transform_happy_path() -> None:
    result = handle_transform_coordinates(
        {
            "source_crs": "EPSG:4326",
            "target_crs": "EPSG:3067",
            "bbox": {"min_x": 24.8, "min_y": 60.1, "max_x": 25.1, "max_y": 60.3},
        }
    )
    assert isinstance(result, TransformCoordinatesOutput)
    assert result.within_finland_bounds is True
    assert result.bbox is not None
    assert result.bbox.min_x < result.bbox.max_x
    assert result.bbox.min_y < result.bbox.max_y
