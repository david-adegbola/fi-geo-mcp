"""Mocked tests for query_heritage_sites_fi (Museovirasto WFS)."""

from __future__ import annotations

import httpx
import respx

from fi_geo_mcp.clients.museovirasto import MUSEOVIRASTO_WFS_PATH, MuseovirastoClient
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.schemas.heritage import QueryHeritageSitesOutput
from fi_geo_mcp.tools.heritage import handle_query_heritage_sites_fi

WFS_URL = f"https://geoserver.museovirasto.fi{MUSEOVIRASTO_WFS_PATH}"
BBOX = {"min_x": 640000, "min_y": 6935000, "max_x": 650000, "max_y": 6945000, "crs": "EPSG:3067"}

MONUMENT = {
    "type": "Feature",
    "id": "muinaisjaannos_alue.3477",
    "geometry": {
        "type": "MultiPolygon",
        "coordinates": [
            [[[641000, 6944000], [641200, 6944000], [641200, 6944200], [641000, 6944000]]]
        ],
    },
    "properties": {
        "mjtunnus": 1000001125,
        "kohdenimi": "Haapajoki            ",
        "kunta": "Joensuu",
        "Laji": "kiinteä muinaisjäännös",
        "tyyppi": "asuinpaikat",
        "alatyyppi": "ei määritelty",
        "ajoitus": "kivikautinen",
        "url": "https://www.kyppi.fi/to.aspx?id=112.1000001125",
    },
}
RKY_LINE = {
    "type": "Feature",
    "id": "rky_viiva.7",
    "geometry": {"type": "LineString", "coordinates": [[642000, 6940000], [644000, 6942000]]},
    "properties": {"ID": 7, "kohdenimi": "Kuopion maantie", "url": "https://www.rky.fi/x"},
}


def _route(respx_mock: respx.MockRouter) -> respx.Route:
    def responder(request: httpx.Request) -> httpx.Response:
        layer = request.url.params["typeNames"]
        features = {
            "rajapinta_suojellut:muinaisjaannos_alue": [MONUMENT],
            "rajapinta_suojellut:rky_viiva": [RKY_LINE],
        }.get(layer, [])
        return httpx.Response(200, json={"type": "FeatureCollection", "features": features})

    return respx_mock.get(url__startswith=WFS_URL).mock(side_effect=responder)


async def test_heritage_sites_merges_layers_and_parses_fields(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    route = _route(respx_mock)
    client = MuseovirastoClient(settings=Settings(), http_client=http_client)
    result = await handle_query_heritage_sites_fi({"bbox": BBOX}, client=client)

    assert route.call_count == 11
    assert isinstance(result, QueryHeritageSitesOutput)
    assert result.count == 2
    monument, line = result.sites
    assert monument.site_id == "1000001125"
    assert monument.name == "Haapajoki"
    assert monument.category == "ancient_monument"
    assert monument.site_type == "asuinpaikat"
    assert monument.dating == "kivikautinen"
    assert monument.municipality == "Joensuu"
    assert monument.register_url.startswith("https://www.kyppi.fi/")
    assert monument.geometry_kind == "area"
    assert line.category == "built_heritage_rky"
    assert line.geometry_kind == "line"
    assert line.centroid is not None
    assert line.centroid.etrs_tm35fin.easting == 643000.0
    assert "Museovirasto" in result.attribution


async def test_heritage_sites_category_filter_limits_layers(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    route = _route(respx_mock)
    client = MuseovirastoClient(settings=Settings(), http_client=http_client)
    result = await handle_query_heritage_sites_fi(
        {"bbox": BBOX, "categories": ["ancient_monument"], "limit": 1}, client=client
    )
    assert route.call_count == 2
    assert isinstance(result, QueryHeritageSitesOutput)
    assert [s.category for s in result.sites] == ["ancient_monument"]


async def test_heritage_sites_rejects_unknown_category(http_client: httpx.AsyncClient) -> None:
    client = MuseovirastoClient(settings=Settings(), http_client=http_client)
    result = await handle_query_heritage_sites_fi(
        {"bbox": BBOX, "categories": ["castles"]}, client=client
    )
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "INVALID_INPUT"
