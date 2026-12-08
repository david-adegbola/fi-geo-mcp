"""Tests for the shared bbox-or-around area input on bbox tools."""

from __future__ import annotations

import httpx
import pytest
import respx
from pydantic import ValidationError

from fi_geo_mcp.clients.syke import (
    SYKE_PROTECTED_SITES_LAYERS,
    SYKE_PROTECTED_SITES_WFS_PATH,
    SykeClient,
)
from fi_geo_mcp.config import Settings
from fi_geo_mcp.crs import transform_point
from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.schemas.common import AroundPoint
from fi_geo_mcp.schemas.constraints import GetSiteConstraintsInput
from fi_geo_mcp.schemas.environment import QueryProtectedAreasOutput
from fi_geo_mcp.schemas.soil import QuerySoilInput
from fi_geo_mcp.tools.environment import handle_query_protected_areas_fi

WFS_URL = f"https://paikkatiedot.ymparisto.fi{SYKE_PROTECTED_SITES_WFS_PATH}"
BBOX = {"min_x": 24.9, "min_y": 60.1, "max_x": 25.0, "max_y": 60.2}


def test_around_tm35fin_builds_square_bbox() -> None:
    req = QuerySoilInput(around={"x": 386000, "y": 6672000, "crs": "EPSG:3067", "radius_m": 250})
    assert req.bbox is not None
    assert req.bbox.crs == "EPSG:3067"
    assert (req.bbox.min_x, req.bbox.min_y, req.bbox.max_x, req.bbox.max_y) == (
        385750,
        6671750,
        386250,
        6672250,
    )


def test_around_wgs84_is_centred_on_transformed_point() -> None:
    req = GetSiteConstraintsInput(around={"x": 24.9526, "y": 60.1694})
    east, north = transform_point(24.9526, 60.1694, "EPSG:4326", "EPSG:3067")
    assert req.bbox is not None
    assert req.bbox.crs == "EPSG:3067"
    assert req.bbox.min_x == pytest.approx(east - 500, abs=0.01)
    assert req.bbox.max_y == pytest.approx(north + 500, abs=0.01)


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"bbox": BBOX, "around": {"x": 24.95, "y": 60.17}},
    ],
)
def test_exactly_one_of_bbox_or_around(payload: dict) -> None:
    with pytest.raises(ValidationError, match="exactly one of 'bbox' or 'around'"):
        QuerySoilInput(**payload)


@pytest.mark.parametrize("radius", [0, -1, 5001])
def test_around_radius_limits(radius: float) -> None:
    with pytest.raises(ValidationError):
        AroundPoint(x=24.95, y=60.17, radius_m=radius)


def test_around_rejects_swapped_wgs84_point() -> None:
    with pytest.raises(ValidationError, match="x=longitude, y=latitude"):
        QuerySoilInput(around={"x": 60.17, "y": 124.95})


def test_bbox_input_still_works() -> None:
    req = QuerySoilInput(bbox=BBOX)
    assert req.bbox is not None
    assert req.bbox.crs == "EPSG:4326"
    assert req.around is None


async def test_protected_areas_accepts_around(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    client = SykeClient(settings=Settings(nls_api_key=None), http_client=http_client)
    route = respx_mock.get(url__startswith=WFS_URL).mock(
        return_value=httpx.Response(
            200, json={"type": "FeatureCollection", "numberMatched": 0, "features": []}
        )
    )

    result = await handle_query_protected_areas_fi(
        {"around": {"x": 641000, "y": 7001000, "crs": "EPSG:3067", "radius_m": 1000}},
        client=client,
    )

    assert isinstance(result, QueryProtectedAreasOutput)
    assert route.call_count == len(SYKE_PROTECTED_SITES_LAYERS)
    bbox_param = route.calls.last.request.url.params["bbox"]
    assert bbox_param == "640000.000,7000000.000,642000.000,7002000.000,EPSG:3067"


async def test_around_outside_finland_is_input_error(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    client = SykeClient(settings=Settings(nls_api_key=None), http_client=http_client)
    result = await handle_query_protected_areas_fi(
        {"around": {"x": 2.35, "y": 48.85}}, client=client
    )
    assert isinstance(result, ToolErrorResponse)
    assert not respx_mock.calls
