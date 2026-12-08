"""Mocked tests for lookup_property_fi and get_terrain_fi (NLS key required). Never live."""

from __future__ import annotations

import math
import re
from collections.abc import Callable

import httpx
import pytest
import respx

from fi_geo_mcp.clients.nls import (
    CADASTRAL_PARCELS_ITEMS_PATH,
    ELEVATION_WCS_PATH,
    NLSClient,
    parse_ascii_grid,
)
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import InvalidInputError, ToolErrorResponse, UpstreamParseError
from fi_geo_mcp.schemas.property import LookupPropertyOutput
from fi_geo_mcp.schemas.terrain import GetTerrainOutput
from fi_geo_mcp.tools.property import (
    display_property_id,
    handle_lookup_property_fi,
    normalise_property_id,
)
from fi_geo_mcp.tools.terrain import choose_cell_size, handle_get_terrain_fi
from tests.conftest import TEST_API_KEY

PARCELS_URL = f"https://avoin-paikkatieto.maanmittauslaitos.fi{CADASTRAL_PARCELS_ITEMS_PATH}"
WCS_URL = f"https://avoin-karttakuva.maanmittauslaitos.fi{ELEVATION_WCS_PATH}"
PID = "04945200021321"


def _square(x0: float, y0: float, size: float) -> dict:
    ring = [[x0, y0], [x0 + size, y0], [x0 + size, y0 + size], [x0, y0 + size], [x0, y0]]
    return {"type": "Polygon", "coordinates": [ring]}


def _parcel(pid: str, x0: float, y0: float, size: float) -> dict:
    return {
        "type": "Feature",
        "geometry": _square(x0, y0, size),
        "properties": {"kiinteistotunnus": pid, "kiinteistotunnuksenEsitysmuoto": "x"},
    }


def _collection(*features: dict) -> dict:
    return {
        "type": "FeatureCollection",
        "features": list(features),
        "meta": {"rekisteritilanneAjantasalla": "true", "rekisteritilannepvm": "2026-12-08"},
    }


def test_property_id_forms() -> None:
    assert normalise_property_id("49-452-2-1321") == PID
    assert normalise_property_id(" 04945200021321 ") == PID
    assert display_property_id(PID) == "49-452-2-1321"
    with pytest.raises(InvalidInputError):
        normalise_property_id("49-452-2")


async def test_property_by_id_uses_basic_auth_and_sums_parcels(
    test_settings: Settings, http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(PARCELS_URL).mock(
        return_value=httpx.Response(
            200,
            json=_collection(
                _parcel(PID, 378000, 6676000, 100),  # 1 ha
                _parcel(PID, 378500, 6676000, 50),  # 0.25 ha
            ),
        )
    )
    client = NLSClient(settings=test_settings, http_client=http_client)

    result = await handle_lookup_property_fi(
        {"property_id": "49-452-2-1321", "include_geometry": True}, client=client
    )

    assert isinstance(result, LookupPropertyOutput)
    assert result.found and result.property_id == PID
    assert result.municipality_code == "049"
    assert result.parcel_count == 2 and result.total_area_ha == 1.25
    assert result.parcels[0].geometry["type"] == "Polygon"
    assert result.register_date == "2026-12-08"
    request = route.calls.last.request
    assert request.url.params["kiinteistotunnus"] == PID
    assert request.url.params["crs"].endswith("/EPSG/0/3067")
    assert request.headers["Authorization"].startswith("Basic ")
    assert TEST_API_KEY not in str(request.url)


async def test_property_at_point_picks_the_containing_parcel(
    test_settings: Settings, http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    other = "04945200029999"

    def serve(request: httpx.Request) -> httpx.Response:
        if "bbox" in request.url.params:  # neighbour first; only PID covers the point
            return httpx.Response(
                200,
                json=_collection(
                    _parcel(other, 380000, 6672000, 5), _parcel(PID, 380005, 6672000, 20)
                ),
            )
        assert request.url.params["kiinteistotunnus"] == PID
        return httpx.Response(
            200,
            json=_collection(_parcel(PID, 380005, 6672000, 20), _parcel(PID, 390000, 6672000, 10)),
        )

    respx_mock.get(PARCELS_URL).mock(side_effect=serve)
    client = NLSClient(settings=test_settings, http_client=http_client)

    result = await handle_lookup_property_fi(
        {"x": 380010, "y": 6672010, "crs": "EPSG:3067"}, client=client
    )

    assert result.property_id == PID
    assert [p.contains_query_point for p in result.parcels] == [True, False]


async def test_property_point_without_parcel_is_not_found(
    test_settings: Settings, http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(PARCELS_URL).mock(return_value=httpx.Response(200, json=_collection()))
    client = NLSClient(settings=test_settings, http_client=http_client)
    result = await handle_lookup_property_fi({"x": 24.94, "y": 60.17}, client=client)
    assert result.found is False


async def test_nls_tools_need_the_callers_key_over_http(
    no_key_settings: Settings, http_client: httpx.AsyncClient
) -> None:
    client = NLSClient(settings=no_key_settings, http_client=http_client)
    prop = await handle_lookup_property_fi(
        {"property_id": PID}, client=client, allow_env_fallback=False
    )
    terrain = await handle_get_terrain_fi({"x": 24.94, "y": 60.17}, client=client)
    assert isinstance(prop, ToolErrorResponse) and prop.error == "MISSING_API_KEY"
    assert isinstance(terrain, ToolErrorResponse) and terrain.error == "MISSING_API_KEY"


async def test_rejected_key_is_redacted(
    test_settings: Settings, http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(PARCELS_URL).mock(return_value=httpx.Response(401))
    client = NLSClient(settings=test_settings, http_client=http_client)
    result = await handle_lookup_property_fi(
        {"property_id": PID}, client=client, secret_value=TEST_API_KEY
    )
    assert result.error == "UPSTREAM_AUTH_ERROR"
    assert TEST_API_KEY not in result.model_dump_json()


def test_lookup_needs_exactly_one_target() -> None:
    from fi_geo_mcp.schemas.property import LookupPropertyInput

    with pytest.raises(ValueError):
        LookupPropertyInput(property_id=PID, x=24.9, y=60.1)
    with pytest.raises(ValueError):
        LookupPropertyInput()


# --- terrain ---------------------------------------------------------------------------

Surface = Callable[[float, float], float | None]


def _wcs_grid(surface: Surface) -> Callable[[httpx.Request], httpx.Response]:
    """Serve an ESRI ASCII grid for the requested subset and scale factor."""

    def serve(request: httpx.Request) -> httpx.Response:
        bounds = {
            m.group(1): (float(m.group(2)), float(m.group(3)))
            for s in request.url.params.get_list("subset")
            if (m := re.fullmatch(r"([EN])\(([-\d.]+),([-\d.]+)\)", s))
        }
        assert set(bounds) == {"E", "N"}
        cell = 2 / float(request.url.params.get("scaleFactor", "1"))
        (e0, e1), (n0, n1) = bounds["E"], bounds["N"]
        ncols, nrows = round((e1 - e0) / cell), round((n1 - n0) / cell)
        lines = [
            f"ncols {ncols}",
            f"nrows {nrows}",
            f"xllcorner {e0}",
            f"yllcorner {n0}",
            f"cellsize {cell}",
        ]
        for r in range(nrows):
            y = n1 - (r + 0.5) * cell
            row = [surface(e0 + (c + 0.5) * cell, y) for c in range(ncols)]
            lines.append(" ".join("-9999" if v is None else f"{v:.3f}" for v in row))
        return httpx.Response(200, text="\n".join(lines) + "\n")

    return serve


def _west_facing(x: float, y: float) -> float:
    return 100.0 + 0.1 * (x - 380000)  # rises to the east, so the slope faces west


async def test_terrain_point_fits_slope_and_aspect(
    test_settings: Settings, http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(WCS_URL).mock(side_effect=_wcs_grid(_west_facing))
    client = NLSClient(settings=test_settings, http_client=http_client)

    result = await handle_get_terrain_fi(
        {"x": 380101, "y": 6672101, "crs": "EPSG:3067"}, client=client
    )

    assert isinstance(result, GetTerrainOutput) and result.mode == "point"
    assert result.point.elevation_m == pytest.approx(110.1, abs=0.01)
    assert result.point.slope_deg == pytest.approx(math.degrees(math.atan(0.1)), abs=0.1)
    assert result.point.aspect_direction == "W"
    assert result.point.aspect_deg == 270
    params = route.calls.last.request.url.params
    assert params["coverageId"] == "korkeusmalli_2m"
    assert params["format"] == "text/plain"
    assert "scaleFactor" not in params


async def test_terrain_area_coarsens_and_summarises(
    test_settings: Settings, http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    def surface(x: float, y: float) -> float | None:
        return None if x < 380100 else _west_facing(x, y)  # first 100 m: no data

    route = respx_mock.get(WCS_URL).mock(side_effect=_wcs_grid(surface))
    client = NLSClient(settings=test_settings, http_client=http_client)
    bbox = {"min_x": 380000, "min_y": 6672000, "max_x": 381000, "max_y": 6673000}

    result = await handle_get_terrain_fi({"bbox": {**bbox, "crs": "EPSG:3067"}}, client=client)

    area = result.area
    assert area.resolution_m == 8  # 1000 m / 200 cells -> next power of two
    assert route.calls.last.request.url.params["scaleFactor"] == "0.25"
    assert area.valid_fraction == pytest.approx(0.904, abs=0.01)
    assert area.slope_mean_deg == pytest.approx(5.7, abs=0.1)
    assert area.slope_classes["moderate"] == 1.0
    assert area.aspect_shares["W"] == 1.0
    assert area.highest_point.etrs_tm35fin.easting > area.lowest_point.etrs_tm35fin.easting
    assert any("8 m grid" in note for note in result.notes)


async def test_terrain_rejects_large_bbox_before_any_request(
    test_settings: Settings, http_client: httpx.AsyncClient
) -> None:
    client = NLSClient(settings=test_settings, http_client=http_client)
    bbox = {"min_x": 380000, "min_y": 6672000, "max_x": 392000, "max_y": 6673000}
    result = await handle_get_terrain_fi({"bbox": {**bbox, "crs": "EPSG:3067"}}, client=client)
    assert isinstance(result, ToolErrorResponse) and result.error == "INVALID_INPUT"


def test_cell_size_and_grid_parsing() -> None:
    assert choose_cell_size(300, 300) == 2
    assert choose_cell_size(10_000, 2_000) == 64
    grid = parse_ascii_grid(b"ncols 2\nnrows 1\nxllcorner 0\nyllcorner 0\ncellsize 2\n1.5 -9999\n")
    assert grid.rows == [[1.5, None]]
    with pytest.raises(UpstreamParseError):
        parse_ascii_grid(b"ncols 3\nnrows 1\nxllcorner 0\nyllcorner 0\ncellsize 2\n1 2\n")
    with pytest.raises(UpstreamParseError):
        parse_ascii_grid(b"<ExceptionReport/>")
