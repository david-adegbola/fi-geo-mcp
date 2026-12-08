"""Mocked tests for query_soil_fi (GTK superficial deposits, ArcGIS REST query)."""

from __future__ import annotations

import httpx
import respx

from fi_geo_mcp.clients.gtk import (
    CENTROID_MAX_AREA_M2,
    GTK_MAAPERA_REST_PATH,
    GtkClient,
    soil_class,
)
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.schemas.soil import QuerySoilOutput
from fi_geo_mcp.tools.soil import handle_query_soil_fi

REST_URL = f"https://gtkdata.gtk.fi{GTK_MAAPERA_REST_PATH}"
QUERY_200K = f"{REST_URL}/49/query"
QUERY_20K = f"{REST_URL}/44/query"
BBOX = {"min_x": 25.9, "min_y": 64.75, "max_x": 26.1, "max_y": 64.85, "crs": "EPSG:4326"}


def _attrs(
    fid: int, surface: str, code: int, base: str, base_code: int, area: float = 2207464.7
) -> dict:
    return {
        "attributes": {
            "OBJECTID": fid,
            "PINTAMAALAJI_KOODI": code,
            "PINTAMAALAJI": surface,
            "POHJAMAALAJI_KOODI": base_code,
            "POHJAMAALAJI": base,
            "SHAPE.AREA": area,
        }
    }


def _geo_feature(fid: int) -> dict:
    return {
        "type": "Feature",
        "id": fid,
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [[452000, 7184000], [453000, 7184000], [453000, 7185000], [452000, 7184000]]
            ],
        },
        "properties": {"OBJECTID": fid},
    }


def _route_by_format(respx_mock: respx.MockRouter, url: str, attrs: dict, geo: dict | None):
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.params["f"] == "geojson":
            return httpx.Response(200, json=geo or {"type": "FeatureCollection", "features": []})
        return httpx.Response(200, json=attrs)

    return respx_mock.get(url__startswith=url).mock(side_effect=handler)


def test_soil_class_from_code_prefix() -> None:
    assert soil_class(195111) == "bedrock"
    assert soil_class(195210) == "till"
    assert soil_class(195310) == "coarse_grained"
    assert soil_class(195413) == "fine_grained"
    assert soil_class(19551891) == "organic"
    assert soil_class(195603) == "water"
    assert soil_class(195602) == "unmapped"
    assert soil_class(None) == "other"


async def test_query_soil_parses_attributes_and_fetches_small_geometries(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    attrs = {
        "features": [
            _attrs(1, "Ohut turvekerros (Tvo) RT", 19551891, "Savi (Sa) RT", 195413),
            _attrs(2, "Vesi (Ve)", 195603, "Vesi (Ve)", 195603, area=CENTROID_MAX_AREA_M2 * 40),
            _attrs(3, "Savi (Sa) RT", 195413, "Savi (Sa) RT", 195413),
        ]
    }
    geo = {"type": "FeatureCollection", "features": [_geo_feature(1)]}
    route = _route_by_format(respx_mock, QUERY_200K, attrs, geo)
    client = GtkClient(settings=Settings(), http_client=http_client)

    result = await handle_query_soil_fi({"bbox": BBOX, "limit": 2}, client=client)

    first, second = (call.request.url.params for call in route.calls)
    assert first["f"] == "json"
    assert first["spatialRel"] == "esriSpatialRelIntersects"
    assert first["returnGeometry"] == "false"
    assert first["inSR"] == "3067"
    assert first["geometryType"] == "esriGeometryEnvelope"
    assert "resultRecordCount" not in first
    min_e, min_n, max_e, max_n = (float(v) for v in first["geometry"].split(","))
    assert 440_000 < min_e < max_e < 460_000 and 7_170_000 < min_n < max_n < 7_195_000
    # Only the small polygon's geometry is requested; the large water polygon is skipped.
    assert second["f"] == "geojson"
    assert second["objectIds"] == "1"
    assert second["outSR"] == "3067"

    assert isinstance(result, QuerySoilOutput)
    assert result.truncated is True
    assert result.count == 2
    assert result.peat_present is True
    assert result.class_counts == {"organic": 1, "water": 1}
    peat, water = result.polygons
    assert peat.polygon_id == "maapera_200k_maalajit.1"
    assert peat.surface_soil == "Ohut turvekerros (Tvo)"
    assert peat.base_soil == "Savi (Sa)"
    assert peat.base_soil_class == "fine_grained"
    assert peat.polygon_area_ha == 220.75
    assert peat.centroid is not None
    assert round(peat.centroid.etrs_tm35fin.easting) == 452667
    assert peat.distance_m is None  # bbox search
    assert water.centroid is None


async def test_query_soil_unmapped_area_skips_geometry_request(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    attrs = {
        "features": [_attrs(7, "Kartoittamaton (0)", 195602, "Kartoittamaton (0)", 195602, 9e9)]
    }
    route = _route_by_format(respx_mock, QUERY_200K, attrs, None)
    client = GtkClient(settings=Settings(), http_client=http_client)

    result = await handle_query_soil_fi(
        {"around": {"x": 24.9526, "y": 60.1694, "radius_m": 200}}, client=client
    )

    assert route.call_count == 1
    assert isinstance(result, QuerySoilOutput)
    assert result.polygons[0].surface_soil_class == "unmapped"
    assert result.polygons[0].centroid is None


async def test_query_soil_20k_layer_and_tm35fin_bbox(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    route = _route_by_format(respx_mock, QUERY_20K, {"features": []}, None)
    client = GtkClient(settings=Settings(), http_client=http_client)
    bbox = {"min_x": 430000, "min_y": 6900000, "max_x": 432000, "max_y": 6902000}
    result = await handle_query_soil_fi(
        {"bbox": {**bbox, "crs": "EPSG:3067"}, "scale": "20k"}, client=client
    )
    params = route.calls.last.request.url.params
    assert params["geometry"] == "430000.00,6900000.00,432000.00,6902000.00"
    assert isinstance(result, QuerySoilOutput)
    assert result.count == 0 and result.peat_present is False


async def test_query_soil_arcgis_error_body_is_upstream_error(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=QUERY_200K).mock(
        return_value=httpx.Response(200, json={"error": {"code": 400, "message": "bad"}})
    )
    client = GtkClient(settings=Settings(), http_client=http_client)
    result = await handle_query_soil_fi({"bbox": BBOX}, client=client)
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "UPSTREAM_HTTP_ERROR"


async def test_query_soil_rejects_bbox_outside_finland(http_client: httpx.AsyncClient) -> None:
    client = GtkClient(settings=Settings(), http_client=http_client)
    bbox = {"min_x": 2.0, "min_y": 48.0, "max_x": 2.1, "max_y": 48.1, "crs": "EPSG:4326"}
    result = await handle_query_soil_fi({"bbox": bbox}, client=client)
    assert isinstance(result, ToolErrorResponse)
