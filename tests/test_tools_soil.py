"""Mocked tests for query_soil_fi (GTK superficial deposits WFS)."""

from __future__ import annotations

import httpx
import respx

from fi_geo_mcp.clients.gtk import GTK_MAAPERA_WFS_PATH, GtkClient, soil_class
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.schemas.soil import QuerySoilOutput
from fi_geo_mcp.tools.soil import handle_query_soil_fi

WFS_URL = f"https://gtkdata.gtk.fi{GTK_MAAPERA_WFS_PATH}"
BBOX = {"min_x": 25.9, "min_y": 64.75, "max_x": 26.1, "max_y": 64.85, "crs": "EPSG:4326"}


def _feature(fid: int, surface: str, code: int, base: str, base_code: int) -> dict:
    return {
        "type": "Feature",
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[25.95, 64.78], [25.97, 64.78], [25.97, 64.79], [25.95, 64.78]]],
        },
        "properties": {
            "GmlID": f"maapera_200k_maalajit.{fid}",
            "OBJECTID": fid,
            "PINTAMAALAJI_KOODI": code,
            "PINTAMAALAJI": surface,
            "POHJAMAALAJI_KOODI": base_code,
            "POHJAMAALAJI": base,
            "SHAPE.AREA": 2207464.7,
        },
    }


def test_soil_class_from_code_prefix() -> None:
    assert soil_class(195111) == "bedrock"
    assert soil_class(195210) == "till"
    assert soil_class(195310) == "coarse_grained"
    assert soil_class(195413) == "fine_grained"
    assert soil_class(19551891) == "organic"
    assert soil_class(195603) == "water"
    assert soil_class(None) == "other"


async def test_query_soil_parses_polygons_and_sends_latlon_bbox(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=WFS_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "type": "FeatureCollection",
                "features": [
                    _feature(1, "Ohut turvekerros (Tvo) RT", 19551891, "Savi (Sa) RT", 195413),
                    _feature(2, "Savi (Sa) RT", 195413, "Savi (Sa) RT", 195413),
                    _feature(3, "Vesi (Ve)", 195603, "Vesi (Ve)", 195603),
                ],
            },
        )
    )
    client = GtkClient(settings=Settings(), http_client=http_client)
    result = await handle_query_soil_fi({"bbox": BBOX, "limit": 2}, client=client)

    params = route.calls.last.request.url.params
    assert params["typeNames"] == "Rajapinnat_GTK_Maapera_WFS:maapera_200k_maalajit"
    assert params["outputFormat"] == "GEOJSON"
    assert params["count"] == "3"
    assert "srsName" not in params
    assert params["bbox"].startswith("64.750000,25.900000,64.850000,26.100000,")
    assert isinstance(result, QuerySoilOutput)
    assert result.truncated is True
    assert result.count == 2
    assert result.peat_present is True
    assert result.class_counts == {"organic": 1, "fine_grained": 1}
    peat = result.polygons[0]
    assert peat.surface_soil == "Ohut turvekerros (Tvo)"
    assert peat.base_soil == "Savi (Sa)"
    assert peat.base_soil_class == "fine_grained"
    assert peat.polygon_area_ha == 220.75
    assert peat.centroid is not None
    assert 25.9 < peat.centroid.wgs84.lon < 26.0


async def test_query_soil_20k_layer_and_tm35fin_bbox(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=WFS_URL).mock(
        return_value=httpx.Response(200, json={"type": "FeatureCollection", "features": []})
    )
    client = GtkClient(settings=Settings(), http_client=http_client)
    bbox = {"min_x": 430000, "min_y": 6900000, "max_x": 432000, "max_y": 6902000}
    result = await handle_query_soil_fi(
        {"bbox": {**bbox, "crs": "EPSG:3067"}, "scale": "20k"}, client=client
    )
    params = route.calls.last.request.url.params
    assert params["typeNames"].endswith("maapera_20k_maalajit")
    lat = float(params["bbox"].split(",")[0])
    assert 62.0 < lat < 62.3
    assert isinstance(result, QuerySoilOutput)
    assert result.count == 0 and result.peat_present is False


async def test_query_soil_rejects_bbox_outside_finland(http_client: httpx.AsyncClient) -> None:
    client = GtkClient(settings=Settings(), http_client=http_client)
    bbox = {"min_x": 2.0, "min_y": 48.0, "max_x": 2.1, "max_y": 48.1, "crs": "EPSG:4326"}
    result = await handle_query_soil_fi({"bbox": bbox}, client=client)
    assert isinstance(result, ToolErrorResponse)
