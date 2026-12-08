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


async def test_heritage_retries_layer_without_count_after_http_400(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    # Museovirasto's backend fails on invalid polygons when count and bbox are combined.
    def responder(request: httpx.Request) -> httpx.Response:
        params = request.url.params
        if params["typeNames"] == "rajapinta_suojellut:muinaisjaannos_alue":
            if "count" in params:
                return httpx.Response(
                    400, text="<ows:ExceptionReport>MakeValid</ows:ExceptionReport>"
                )
            return httpx.Response(200, json={"type": "FeatureCollection", "features": [MONUMENT]})
        return httpx.Response(200, json={"type": "FeatureCollection", "features": []})

    respx_mock.get(url__startswith=WFS_URL).mock(side_effect=responder)
    client = MuseovirastoClient(settings=Settings(), http_client=http_client)
    result = await handle_query_heritage_sites_fi({"bbox": BBOX}, client=client)

    assert isinstance(result, QueryHeritageSitesOutput)
    assert result.count == 1
    assert result.sites[0].name == "Haapajoki"
    assert result.warnings == []


async def test_heritage_skips_failing_layer_with_warning(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    def responder(request: httpx.Request) -> httpx.Response:
        if request.url.params["typeNames"] == "rajapinta_suojellut:muinaisjaannos_alue":
            return httpx.Response(500, text="boom")
        features = (
            [RKY_LINE] if request.url.params["typeNames"] == "rajapinta_suojellut:rky_viiva" else []
        )
        return httpx.Response(200, json={"type": "FeatureCollection", "features": features})

    respx_mock.get(url__startswith=WFS_URL).mock(side_effect=responder)
    client = MuseovirastoClient(settings=Settings(), http_client=http_client)
    result = await handle_query_heritage_sites_fi({"bbox": BBOX}, client=client)

    assert isinstance(result, QueryHeritageSitesOutput)
    assert [s.name for s in result.sites] == ["Kuopion maantie"]
    assert len(result.warnings) == 1
    assert "muinaisjaannos_alue" in result.warnings[0]


async def test_heritage_all_layers_failing_is_an_error(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=WFS_URL).mock(return_value=httpx.Response(503, text="down"))
    client = MuseovirastoClient(settings=Settings(), http_client=http_client)
    result = await handle_query_heritage_sites_fi({"bbox": BBOX}, client=client)
    assert isinstance(result, ToolErrorResponse)


async def test_heritage_drops_features_outside_bbox(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    # The server's bbox filter returns features kilometres outside the bbox; drop them.
    far_point = {
        "type": "Feature",
        "id": "muinaisjaannos_piste.1",
        "geometry": {"type": "Point", "coordinates": [651000, 6955000]},
        "properties": {"mjtunnus": 1, "kohdenimi": "Far away"},
    }

    def responder(request: httpx.Request) -> httpx.Response:
        features = {
            "rajapinta_suojellut:muinaisjaannos_alue": [MONUMENT],
            "rajapinta_suojellut:muinaisjaannos_piste": [far_point],
        }.get(request.url.params["typeNames"], [])
        return httpx.Response(200, json={"type": "FeatureCollection", "features": features})

    route = respx_mock.get(url__startswith=WFS_URL).mock(side_effect=responder)
    client = MuseovirastoClient(settings=Settings(), http_client=http_client)
    result = await handle_query_heritage_sites_fi({"bbox": BBOX, "limit": 1}, client=client)

    assert isinstance(result, QueryHeritageSitesOutput)
    assert [s.name for s in result.sites] == ["Haapajoki"]
    assert result.truncated is False
    assert route.calls.last.request.url.params["count"] == "201"


def _world_heritage(oid: int, site_id: int, name: str, area_type: str, x0: int) -> dict:
    """A maailmanperinto_alue feature shaped like the live layer's records."""
    return {
        "type": "Feature",
        "id": f"maailmanperinto_alue.{oid}",
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [[x0, 6941000], [x0 + 500, 6941000], [x0 + 500, 6941500], [x0, 6941000]]
            ],
        },
        "properties": {"OBJECTID": oid, "ID": site_id, "Nimi": name, "aluetyyppi": area_type},
    }


async def test_world_heritage_keeps_site_buffer_zone_and_serial_parts_apart(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    """The layer reuses one ID for a site and its buffer zone, and across serial-site parts."""
    features = [
        _world_heritage(26, 583, "Suomenlinna", "Kohde", 641000),
        _world_heritage(429, 583, "Suomenlinna", "Suoja-alue", 642000),
        _world_heritage(435, 1187, "Struven ketju / Aavasaksa", "Kohde", 643000),
        _world_heritage(438, 1187, "Struven ketju / Mustaviiri", "Kohde", 644000),
    ]

    def responder(request: httpx.Request) -> httpx.Response:
        layer = request.url.params["typeNames"]
        found = features if layer == "rajapinta_suojellut:maailmanperinto_alue" else []
        return httpx.Response(200, json={"type": "FeatureCollection", "features": found})

    respx_mock.get(url__startswith=WFS_URL).mock(side_effect=responder)
    client = MuseovirastoClient(settings=Settings(), http_client=http_client)
    result = await handle_query_heritage_sites_fi(
        {"bbox": BBOX, "categories": ["world_heritage"]}, client=client
    )

    assert isinstance(result, QueryHeritageSitesOutput)
    got = sorted((s.name, s.buffer_zone) for s in result.sites)
    assert got == [
        ("Struven ketju / Aavasaksa", False),
        ("Struven ketju / Mustaviiri", False),
        ("Suomenlinna", False),
        ("Suomenlinna", True),
    ]
    notes = [n for n in result.limitations if "buffer zone" in n]
    assert len(notes) == 1 and "Suomenlinna" in notes[0]


async def test_buffer_zone_flag_is_only_for_world_heritage(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    _route(respx_mock)
    client = MuseovirastoClient(settings=Settings(), http_client=http_client)
    result = await handle_query_heritage_sites_fi({"bbox": BBOX}, client=client)
    assert isinstance(result, QueryHeritageSitesOutput)
    assert not any(s.buffer_zone for s in result.sites)
    assert not any("buffer zone" in n for n in result.limitations)
