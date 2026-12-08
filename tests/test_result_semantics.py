"""What area results establish: true radius, result_status, limitations, heritage fairness."""

from __future__ import annotations

import httpx
import respx

from fi_geo_mcp.area import CIRCLE_CANDIDATES, SearchArea
from fi_geo_mcp.clients.gtk import GTK_MAAPERA_REST_PATH, GtkClient
from fi_geo_mcp.clients.metsakeskus import (
    METSAKESKUS_FOREST_USE_WFS_PATH,
    METSAKESKUS_STAND_WFS_PATH,
    MetsakeskusClient,
)
from fi_geo_mcp.clients.museovirasto import MUSEOVIRASTO_WFS_PATH, MuseovirastoClient
from fi_geo_mcp.clients.syke import SykeClient
from fi_geo_mcp.config import Settings
from fi_geo_mcp.schemas.common import AreaInput
from fi_geo_mcp.schemas.forestry import QueryForestStandsOutput, QueryHarvestNoticesOutput
from fi_geo_mcp.schemas.heritage import QueryHeritageSitesOutput
from fi_geo_mcp.schemas.hydrology import QueryGroundwaterFloodOutput
from fi_geo_mcp.schemas.soil import QuerySoilOutput
from fi_geo_mcp.tools._common import search_area
from fi_geo_mcp.tools.forestry import (
    handle_query_forest_stands_fi,
    handle_query_harvest_notices_fi,
)
from fi_geo_mcp.tools.heritage import handle_query_heritage_sites_fi
from fi_geo_mcp.tools.hydrology import handle_query_groundwater_flood_fi
from fi_geo_mcp.tools.soil import handle_query_soil_fi

E, N = 645000.0, 6940000.0  # Central Finland, EPSG:3067
AROUND = {"x": E, "y": N, "crs": "EPSG:3067", "radius_m": 300}
STANDS_URL = f"https://avoin.metsakeskus.fi{METSAKESKUS_STAND_WFS_PATH}"
NOTICES_URL = f"https://avoin.metsakeskus.fi{METSAKESKUS_FOREST_USE_WFS_PATH}"
HERITAGE_URL = f"https://geoserver.museovirasto.fi{MUSEOVIRASTO_WFS_PATH}"
GTK_QUERY = f"https://gtkdata.gtk.fi{GTK_MAAPERA_REST_PATH}/49/query"
GE_URL = "https://paikkatiedot.ymparisto.fi/geoserver/inspire_ge/wfs"
NZ_URL = "https://paikkatiedot.ymparisto.fi/geoserver/inspire_nz/wfs"


def _point(fid: str, de: float, dn: float, **props: object) -> dict:
    return {
        "type": "Feature",
        "id": fid,
        "geometry": {"type": "Point", "coordinates": [E + de, N + dn]},
        "properties": props,
    }


def _fc(*features: dict) -> dict:
    return {"type": "FeatureCollection", "features": list(features)}


# --- SearchArea -------------------------------------------------------------------------


def test_circle_excludes_square_corners_and_measures_distance() -> None:
    area = SearchArea(bbox=(E - 300, N - 300, E + 300, N + 300), centre=(E, N), radius_m=300)
    corner = {"type": "Point", "coordinates": [E + 250, N + 250]}  # in the square, 354 m away
    near = {"type": "Point", "coordinates": [E + 100, N]}
    around_centre = {
        "type": "Polygon",
        "coordinates": [[[E - 5, N - 5], [E + 5, N - 5], [E + 5, N + 5], [E - 5, N - 5]]],
    }
    assert area.locate(corner) == (False, 353.6)
    assert area.locate(near) == (True, 100.0)
    assert area.locate(around_centre)[1] == 0.0
    assert area.locate(None) == (True, None)
    assert area.buffered(50).radius_m == 350
    assert area.buffered(50).bbox == (E - 350, N - 350, E + 350, N + 350)


def test_square_shape_keeps_the_old_square_search() -> None:
    req = AreaInput.model_validate({"around": {**AROUND, "shape": "square"}})
    area = search_area(req)
    assert not area.is_circle
    assert area.bbox == (E - 300, N - 300, E + 300, N + 300)
    assert search_area(AreaInput.model_validate({"around": AROUND})).is_circle


# --- Client-side circle filter ----------------------------------------------------------


async def test_circle_search_drops_corner_features_and_sorts_by_distance(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=STANDS_URL).mock(
        return_value=httpx.Response(
            200,
            json=_fc(
                _point("corner", 280, 280, standid="corner"),
                _point("far", 200, 0, standid="far"),
                _point("near", 0, -50, standid="near"),
            ),
        )
    )
    client = MetsakeskusClient(settings=Settings(), http_client=http_client)
    result = await handle_query_forest_stands_fi({"around": AROUND}, client=client)

    assert isinstance(result, QueryForestStandsOutput)
    assert route.calls.last.request.url.params["count"] == str(CIRCLE_CANDIDATES + 1)
    assert [s.stand_id for s in result.stands] == ["near", "far"]
    assert [s.distance_m for s in result.stands] == [50.0, 200.0]
    assert result.result_status == "found"
    assert result.search_area is not None
    assert result.search_area.shape == "circle"
    assert result.search_area.radius_m == 300
    assert "Searched within 300 m of the point" in result.limitations[0]


async def test_empty_forest_result_says_what_it_does_not_establish(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=STANDS_URL).mock(return_value=httpx.Response(200, json=_fc()))
    client = MetsakeskusClient(settings=Settings(), http_client=http_client)
    result = await handle_query_forest_stands_fi({"around": AROUND}, client=client)

    assert isinstance(result, QueryForestStandsOutput)
    assert result.result_status == "none_found"
    text = " ".join(result.limitations)
    assert "privately owned forest" in text
    assert "does not mean no forest" in text


async def test_truncated_result_status_and_limitation(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    features = [_point(f"s{i}", i, 0, standid=f"s{i}") for i in range(4)]
    respx_mock.get(url__startswith=STANDS_URL).mock(
        return_value=httpx.Response(200, json=_fc(*features))
    )
    client = MetsakeskusClient(settings=Settings(), http_client=http_client)
    result = await handle_query_forest_stands_fi({"around": AROUND, "limit": 2}, client=client)

    assert isinstance(result, QueryForestStandsOutput)
    assert result.result_status == "truncated"
    assert result.truncated is True
    assert any("More features match than the 2 returned" in x for x in result.limitations)


# --- Server-side circle filter ----------------------------------------------------------


async def test_cql_queries_use_dwithin_for_a_circle(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=NOTICES_URL).mock(
        return_value=httpx.Response(200, json=_fc(_point("n1", 30, 40)))
    )
    client = MetsakeskusClient(settings=Settings(), http_client=http_client)
    result = await handle_query_harvest_notices_fi({"around": AROUND}, client=client)

    cql = route.calls.last.request.url.params["CQL_FILTER"]
    assert cql == (
        "(VALID_NOW=1) AND DWITHIN(GEOMETRY,POINT(645000.000 6940000.000),300.000,meters)"
    )
    assert isinstance(result, QueryHarvestNoticesOutput)
    assert result.notices[0].distance_m == 50.0


async def test_soil_circle_uses_arcgis_distance_and_all_unmapped_is_not_mapped(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    unmapped = {
        "attributes": {
            "OBJECTID": 7,
            "PINTAMAALAJI_KOODI": 195602,
            "PINTAMAALAJI": "Kartoittamaton (0)",
            "SHAPE.AREA": 9e9,
        }
    }
    route = respx_mock.get(url__startswith=GTK_QUERY).mock(
        return_value=httpx.Response(200, json={"features": [unmapped]})
    )
    client = GtkClient(settings=Settings(), http_client=http_client)
    result = await handle_query_soil_fi({"around": AROUND}, client=client)

    params = route.calls.last.request.url.params
    assert params["geometryType"] == "esriGeometryPoint"
    assert params["geometry"] == "645000.00,6940000.00"
    assert params["distance"] == "300.00"
    assert params["units"] == "esriSRUnit_Meter"
    assert isinstance(result, QuerySoilOutput)
    assert result.result_status == "not_mapped"
    assert any("say nothing about the soil" in x for x in result.limitations)


# --- Heritage: merging, fair limit, per-category truncation ------------------------------


def _heritage_route(respx_mock: respx.MockRouter, layers: dict[str, list[dict]]) -> respx.Route:
    def responder(request: httpx.Request) -> httpx.Response:
        layer = request.url.params["typeNames"].removeprefix("rajapinta_suojellut:")
        if layer == "fail":
            return httpx.Response(503, text="down")
        features = layers.get(layer)
        if features is None and "fail" in layers:
            return httpx.Response(503, text="down")
        return httpx.Response(200, json=_fc(*(features or [])))

    return respx_mock.get(url__startswith=HERITAGE_URL).mock(side_effect=responder)


def _site_area(mjtunnus: int, de: float, dn: float) -> dict:
    return {
        "type": "Feature",
        "id": f"a.{mjtunnus}",
        "geometry": {
            "type": "Polygon",
            "coordinates": [
                [
                    [E + de, N + dn],
                    [E + de + 20, N + dn],
                    [E + de + 20, N + dn + 20],
                    [E + de, N + dn],
                ]
            ],
        },
        "properties": {"mjtunnus": mjtunnus, "kohdenimi": f"Site {mjtunnus}"},
    }


async def test_heritage_lists_a_site_once_when_stored_as_point_and_area(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    _heritage_route(
        respx_mock,
        {
            "muinaisjaannos_alue": [_site_area(1, 100, 0)],
            "muinaisjaannos_piste": [_point("p.1", 110, 10, mjtunnus=1, kohdenimi="Site 1")],
        },
    )
    client = MuseovirastoClient(settings=Settings(), http_client=http_client)
    result = await handle_query_heritage_sites_fi({"around": AROUND}, client=client)

    assert isinstance(result, QueryHeritageSitesOutput)
    assert result.count == 1
    site = result.sites[0]
    assert site.geometry_kind == "area"
    assert site.geometry_kinds == ["area", "point"]
    assert site.distance_m == 100.0
    assert result.matched_by_category == {"ancient_monument": 1}


async def test_heritage_shares_the_limit_across_categories(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    _heritage_route(
        respx_mock,
        {
            "muinaisjaannos_alue": [_site_area(i, 40 * i, 0) for i in (3, 1, 2)],
            "rky_piste": [_point("r.9", 0, 250, ID=9, kohdenimi="Manor")],
        },
    )
    client = MuseovirastoClient(settings=Settings(), http_client=http_client)
    result = await handle_query_heritage_sites_fi({"around": AROUND, "limit": 2}, client=client)

    assert isinstance(result, QueryHeritageSitesOutput)
    # The nearest monument and the RKY site, not the two nearest monuments.
    assert [(s.category, s.site_id) for s in result.sites] == [
        ("ancient_monument", "1"),
        ("built_heritage_rky", "9"),
    ]
    assert result.matched_by_category == {"ancient_monument": 3, "built_heritage_rky": 1}
    assert result.truncated_categories == ["ancient_monument"]
    assert result.result_status == "truncated"
    assert any("ancient_monument" in x for x in result.limitations)


async def test_heritage_failed_layer_makes_result_partial(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    _heritage_route(respx_mock, {"muinaisjaannos_alue": [], "fail": []})
    client = MuseovirastoClient(settings=Settings(), http_client=http_client)
    result = await handle_query_heritage_sites_fi(
        {"around": AROUND, "categories": ["ancient_monument"]}, client=client
    )

    assert isinstance(result, QueryHeritageSitesOutput)
    assert result.count == 0
    assert result.result_status == "partial"
    assert any("unknown, not absent" in x for x in result.limitations)


# --- Flood mapping coverage --------------------------------------------------------------


async def test_no_flood_map_and_nothing_found_is_not_mapped(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=GE_URL).mock(return_value=httpx.Response(200, json=_fc()))
    nz = respx_mock.get(url__startswith=NZ_URL).mock(return_value=httpx.Response(200, json=_fc()))
    client = SykeClient(settings=Settings(), http_client=http_client)
    result = await handle_query_groundwater_flood_fi({"around": AROUND}, client=client)

    assert isinstance(result, QueryGroundwaterFloodOutput)
    assert result.result_status == "not_mapped"
    assert any("river flood exposure here is unknown" in x for x in result.limitations)
    # Flood layers carry no geometry, so the circle is tested by the server.
    assert all("DWITHIN(geom," in c.request.url.params["CQL_FILTER"] for c in nz.calls)
