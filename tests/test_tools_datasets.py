"""Mocked tests for search_datasets_fi (avoindata.suomi.fi CKAN)."""

from __future__ import annotations

import httpx
import respx

from fi_geo_mcp.clients.avoindata import AVOINDATA_PACKAGE_SEARCH_PATH, AvoindataClient
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.schemas.datasets import SearchDatasetsOutput
from fi_geo_mcp.tools.datasets import handle_search_datasets_fi

SEARCH_URL = f"https://avoindata.suomi.fi{AVOINDATA_PACKAGE_SEARCH_PATH}"
PACKAGE = {
    "name": "metsavarakuviot",
    "title": "Metsävarakuviot",
    "title_translated": {"fi": "Metsävarakuviot"},
    "notes": "x " * 400,
    "license_title": "Creative Commons Attribution 4.0",
    "metadata_modified": "2026-11-18T12:43:04.526405",
    "organization": {
        "title": "Suomen metsäkeskus",
        "title_translated": '{"fi": "Suomen metsäkeskus", "en": "Finnish forest centre"}',
    },
    "resources": [
        {"format": "PDF", "url": "https://www.metsakeskus.fi/doc.pdf"},
        {"format": "", "url": "https://avoin.metsakeskus.fi/rajapinnat/v1/stand/ows?"},
        {"format": "WFS", "url": "http://insecure.example/ows"},
    ],
}


async def test_search_datasets_parses_translations_formats_and_urls(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    route = respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(
            200, json={"success": True, "result": {"count": 16, "results": [PACKAGE]}}
        )
    )
    client = AvoindataClient(settings=Settings(), http_client=http_client)
    result = await handle_search_datasets_fi(
        {"query": "  metsävara ", "lang": "en", "limit": 3}, client=client
    )

    params = route.calls.last.request.url.params
    assert params["q"] == "metsävara"
    assert params["rows"] == "3"
    assert isinstance(result, SearchDatasetsOutput)
    assert result.total_matches == 16
    dataset = result.datasets[0]
    assert dataset.title == "Metsävarakuviot"
    assert dataset.publisher == "Finnish forest centre"
    assert dataset.formats == ["PDF", "WFS"]
    assert dataset.modified == "2026-11-18"
    assert dataset.description is not None and len(dataset.description) <= 300
    assert dataset.landing_url == "https://avoindata.suomi.fi/data/en/dataset/metsavarakuviot"
    assert dataset.resource_urls == [
        "https://www.metsakeskus.fi/doc.pdf",
        "https://avoin.metsakeskus.fi/rajapinnat/v1/stand/ows?",
    ]
    assert "own license" in result.attribution


async def test_search_datasets_rejects_blank_query(http_client: httpx.AsyncClient) -> None:
    client = AvoindataClient(settings=Settings(), http_client=http_client)
    result = await handle_search_datasets_fi({"query": "   "}, client=client)
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "INVALID_INPUT"


async def test_search_datasets_unsuccessful_response_is_parse_error(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(200, json={"success": False, "error": {"message": "x"}})
    )
    client = AvoindataClient(settings=Settings(), http_client=http_client)
    result = await handle_search_datasets_fi({"query": "metsä"}, client=client)
    assert isinstance(result, ToolErrorResponse)
    assert result.error == "UPSTREAM_PARSE_ERROR"
