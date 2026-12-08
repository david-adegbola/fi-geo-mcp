"""Tests for render_map_fi (SVG) and export_fi (GeoJSON/CSV)."""

from __future__ import annotations

import csv
import io
import json
import xml.etree.ElementTree as ET

from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.schemas.output import ExportOutput, RenderMapOutput
from fi_geo_mcp.tools.output import handle_export_fi, handle_render_map_fi

SVG_NS = "{http://www.w3.org/2000/svg}"


def _square(x0: float, y0: float, size: float = 200) -> dict:
    ring = [[x0, y0], [x0 + size, y0], [x0 + size, y0 + size], [x0, y0 + size], [x0, y0]]
    return {"type": "Polygon", "coordinates": [ring]}


FEATURES_3067 = [
    {"geometry": _square(430000, 6900000), "properties": {"name": "Stand <A> & co", "ha": 4}},
    {
        "geometry": {"type": "LineString", "coordinates": [[430000, 6900300], [430400, 6900350]]},
        "properties": {"name": "Brook"},
    },
    {"geometry": {"type": "Point", "coordinates": [430300, 6900100]}, "properties": None},
]


async def test_render_map_produces_valid_svg_with_escaped_labels() -> None:
    result = await handle_render_map_fi(
        {
            "features": FEATURES_3067,
            "crs": "EPSG:3067",
            "title": "Site & surroundings",
            "attributions": ["Contains data from SYKE, CC BY 4.0."],
            "width": 600,
        }
    )
    assert isinstance(result, RenderMapOutput)
    root = ET.fromstring(result.svg.split("\n", 1)[1])  # noqa: S314 - our own SVG output
    assert root.tag == f"{SVG_NS}svg"
    assert root.get("width") == "600"
    assert len(root.findall(f"{SVG_NS}path")) >= 2  # polygon + north arrow
    assert len(root.findall(f"{SVG_NS}polyline")) == 1
    assert len(root.findall(f"{SVG_NS}circle")) == 1
    texts = [t.text for t in root.iter(f"{SVG_NS}text")]
    assert "Stand <A> & co" in texts
    assert "Site & surroundings" in texts
    assert "Contains data from SYKE, CC BY 4.0." in texts
    assert any(t and t.endswith(" m") for t in texts)  # scale bar
    assert result.notes == []
    min_e, min_n, max_e, max_n = result.bbox_tm35fin
    assert min_e < 430000 < 430400 < max_e and min_n < 6900000 < 6900350 < max_n


async def test_render_single_point_in_wgs84_notes_missing_attribution() -> None:
    result = await handle_render_map_fi(
        {"features": [{"geometry": {"type": "Point", "coordinates": [25.0, 62.0]}}]}
    )
    assert isinstance(result, RenderMapOutput)
    assert result.height > 100
    assert result.notes and "attribution" in result.notes[0]


async def test_export_geojson_in_wgs84() -> None:
    result = await handle_export_fi(
        {"features": FEATURES_3067[:1], "crs": "EPSG:3067", "filename": "stands"}
    )
    assert isinstance(result, ExportOutput)
    assert result.filename == "stands.geojson"
    assert result.mime_type == "application/geo+json"
    doc = json.loads(result.content)
    feature = doc["features"][0]
    assert feature["properties"]["ha"] == 4
    lon, lat = feature["geometry"]["coordinates"][0][0]
    assert 25.0 < lon < 26.0 and 62.0 < lat < 62.5


async def test_export_csv_escapes_formulas_and_keeps_tm35fin() -> None:
    features = [
        {
            "geometry": {"type": "Point", "coordinates": [430000, 6900000]},
            "properties": {"name": '=HYPERLINK("x")', "tags": ["a", "b"]},
        },
        {
            "geometry": {"type": "Point", "coordinates": [430010, 6900010]},
            "properties": {"other": 1.5},
        },
    ]
    result = await handle_export_fi(
        {"features": features, "crs": "EPSG:3067", "format": "csv", "output_crs": "EPSG:3067"}
    )
    assert isinstance(result, ExportOutput)
    rows = list(csv.reader(io.StringIO(result.content)))
    assert rows[0] == ["name", "tags", "other", "geometry_wkt"]
    assert rows[1][0] == '\'=HYPERLINK("x")'
    assert rows[1][1] == '["a", "b"]'
    assert rows[1][3] == "POINT (430000 6900000)"
    assert rows[2] == ["", "", "1.5", "POINT (430010 6900010)"]


async def test_output_rejects_bad_input() -> None:
    bad_name = await handle_export_fi(
        {"features": FEATURES_3067[:1], "crs": "EPSG:3067", "filename": "../etc/passwd"}
    )
    assert isinstance(bad_name, ToolErrorResponse) and bad_name.error == "INVALID_INPUT"
    outside = await handle_render_map_fi(
        {"features": [{"geometry": {"type": "Point", "coordinates": [2.35, 48.85]}}]}
    )
    assert isinstance(outside, ToolErrorResponse) and outside.error == "OUT_OF_FINLAND_BOUNDS"
    empty = await handle_render_map_fi({"features": []})
    assert isinstance(empty, ToolErrorResponse) and empty.error == "INVALID_INPUT"
