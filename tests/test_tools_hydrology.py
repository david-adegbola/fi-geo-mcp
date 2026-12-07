"""Mocked tests for query_groundwater_flood_fi (SYKE groundwater and flood hazard WFS)."""

from __future__ import annotations

import httpx
import respx

from fi_geo_mcp.clients.syke import SykeClient
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.schemas.hydrology import QueryGroundwaterFloodOutput
from fi_geo_mcp.tools.hydrology import handle_query_groundwater_flood_fi

GE_URL = "https://paikkatiedot.ymparisto.fi/geoserver/inspire_ge/wfs"
NZ_URL = "https://paikkatiedot.ymparisto.fi/geoserver/inspire_nz/wfs"
BBOX = {"min_x": 220000, "min_y": 6830000, "max_x": 224000, "max_y": 6834000, "crs": "EPSG:3067"}

GROUNDWATER = {
    "type": "Feature",
    "geometry": {
        "type": "Polygon",
        "coordinates": [
            [[221000, 6831000], [222000, 6831000], [222000, 6832000], [221000, 6831000]]
        ],
    },
    "properties": {
        "tunnus": "0410905",
        "muodaluetunnus": "0410905 V",
        "nimi": "Ahvenisto-Parola",
        "alueluokka": "1",
        "alueluokka_selite": "Vedenhankintaa varten tärkeä pohjavesialue",
        "kuntanimi": "Hämeenlinna",
        "palapvaluepisara_km2": 9,
        "palamuodaluepisara_km2": 5.95,
        "muodostumisarvio": 5300,
        "tilamaara": "Hyvä",
        "tilakemia": "Hyvä",
        "kokonaisriski": "Riskialue",
        "subtype": "Muodostumisalue",
    },
}


def _fc(*props: dict) -> dict:
    return {
        "type": "FeatureCollection",
        "features": [{"type": "Feature", "geometry": None, "properties": p} for p in props],
    }


def _nz_response(request: httpx.Request) -> httpx.Response:
    layer = request.url.params["typeNames"]
    if layer.endswith("Merkittavat_tulvariskialueet"):
        return httpx.Response(200, json=_fc({"nimi": "Pori", "merkittavyys": "Merkittävä"}))
    if "Tulvavaarakartoitetut_alueet_Vesistotulva" in layer:
        return httpx.Response(200, json=_fc({"nimi": "Porin tulvakartta"}))
    if "Tulvavaarakartoitetut_alueet_Meritulva" in layer:
        return httpx.Response(200, json=_fc())
    if layer.endswith("Vesistotulva_1_100a"):
        cql = request.url.params["CQL_FILTER"]
        assert "BBOX(geom," in cql
        assert request.url.params["sortBy"] == "syvsuojluokka_id D"
        if "BETWEEN 1 AND 11" in cql:
            return httpx.Response(
                200,
                json=_fc(
                    {"syvsuojluokka": "0.5 - 1 m"},
                    {"syvsuojluokka": "0.5 - 1 m"},
                    {"syvsuojluokka": "0 - 0.5 m"},
                ),
            )
        return httpx.Response(200, json=_fc({"syvsuojluokka": "tulvasuojeltu"}))
    if layer.endswith("Meritulva_1_1000a"):
        return httpx.Response(503, text="down")
    return httpx.Response(200, json=_fc())


async def test_groundwater_and_flood_with_partial_failure(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    ge = respx_mock.get(url__startswith=GE_URL).mock(
        return_value=httpx.Response(
            200, json={"type": "FeatureCollection", "features": [GROUNDWATER]}
        )
    )
    nz = respx_mock.get(url__startswith=NZ_URL).mock(side_effect=_nz_response)
    client = SykeClient(settings=Settings(), http_client=http_client)
    result = await handle_query_groundwater_flood_fi({"bbox": BBOX}, client=client)

    assert isinstance(result, QueryGroundwaterFloodOutput)
    assert ge.call_count == 1
    assert nz.call_count == 15
    flood_params = [c.request.url.params for c in nz.calls]
    assert all("propertyName" in p for p in flood_params)
    area = result.groundwater_areas[0]
    assert area.area_code == "0410905 V"
    assert area.area_class == "1"
    assert area.area_km2 == 5.95
    assert area.recharge_m3_per_day == 5300
    assert area.at_risk == "Riskialue"
    assert area.centroid is not None
    assert result.flood_mapped == {"river": "Porin tulvakartta"}
    zones = {(z.flood_type, z.return_period_years): z for z in result.flood_zones}
    assert len(zones) == 5
    assert zones[("river", 100)].intersects is True
    assert zones[("river", 100)].depth_classes == ["0.5 - 1 m", "0 - 0.5 m"]
    assert zones[("river", 100)].protected_by_structures is True
    assert zones[("river", 20)].intersects is False
    assert zones[("river", 20)].protected_by_structures is False
    assert ("sea", 1000) not in zones
    assert result.flood_risk_areas[0].name == "Pori"
    assert len(result.warnings) == 1
    assert result.warnings[0].startswith("flood_sea_1_1000a: UPSTREAM_")
    assert "CC BY 4.0" in result.attribution


async def test_groundwater_only_skips_flood_layers(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=GE_URL).mock(
        return_value=httpx.Response(200, json={"type": "FeatureCollection", "features": []})
    )
    nz = respx_mock.get(url__startswith=NZ_URL)
    client = SykeClient(settings=Settings(), http_client=http_client)
    result = await handle_query_groundwater_flood_fi(
        {"bbox": BBOX, "include": ["groundwater"]}, client=client
    )
    assert isinstance(result, QueryGroundwaterFloodOutput)
    assert nz.call_count == 0
    assert result.flood_zones == [] and result.warnings == []


async def test_all_layers_failing_returns_error(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=GE_URL).mock(return_value=httpx.Response(502))
    client = SykeClient(settings=Settings(), http_client=http_client)
    result = await handle_query_groundwater_flood_fi(
        {"bbox": BBOX, "include": ["groundwater"]}, client=client
    )
    assert isinstance(result, ToolErrorResponse)
    assert result.error.startswith("UPSTREAM_")
