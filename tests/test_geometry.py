"""Tests for GeoJSON geometry centroids used in provider summaries."""

from __future__ import annotations

from fi_geo_mcp.clients.base import extract_geometry_centroid


def test_polygon_centroid_accounts_for_holes() -> None:
    centroid = extract_geometry_centroid(
        {
            "type": "Polygon",
            "coordinates": [
                [[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]],
                [[2, 2], [4, 2], [4, 4], [2, 4], [2, 2]],
            ],
        }
    )

    assert centroid is not None
    assert centroid.etrs_tm35fin.easting == 5.083
    assert centroid.etrs_tm35fin.northing == 5.083


def test_multipolygon_centroid_is_area_weighted() -> None:
    centroid = extract_geometry_centroid(
        {
            "type": "MultiPolygon",
            "coordinates": [
                [[[0, 0], [2, 0], [2, 2], [0, 2], [0, 0]]],
                [[[10, 10], [14, 10], [14, 14], [10, 14], [10, 10]]],
            ],
        }
    )

    assert centroid is not None
    assert centroid.etrs_tm35fin.easting == 9.8
    assert centroid.etrs_tm35fin.northing == 9.8


def test_polygon_with_invalid_coordinate_has_no_centroid() -> None:
    centroid = extract_geometry_centroid(
        {
            "type": "Polygon",
            "coordinates": [
                [[0, 0], [1, 0], ["invalid", 1], [0, 1], [0, 0]],
            ],
        }
    )

    assert centroid is None


def test_point_with_non_finite_coordinate_has_no_centroid() -> None:
    centroid = extract_geometry_centroid({"type": "Point", "coordinates": [float("nan"), 60.0]})

    assert centroid is None
