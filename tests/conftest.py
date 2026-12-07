"""Shared pytest fixtures for fi-geo-mcp tests."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest
from pydantic import SecretStr

from fi_geo_mcp.clients.base import build_async_http_client
from fi_geo_mcp.clients.nls import NLSClient
from fi_geo_mcp.config import Settings

TEST_API_KEY = "super-secret-nls-key-123"
TEST_BASE_URL = "https://avoin-paikkatieto.maanmittauslaitos.fi"


@pytest.fixture
def test_settings() -> Settings:
    return Settings(
        nls_api_key=SecretStr(TEST_API_KEY),
        nls_base_url=TEST_BASE_URL,
        nls_timeout_seconds=5.0,
    )


@pytest.fixture
def no_key_settings() -> Settings:
    return Settings(
        nls_api_key=None,
        nls_base_url=TEST_BASE_URL,
        nls_timeout_seconds=5.0,
    )


@pytest.fixture
async def http_client() -> AsyncIterator[httpx.AsyncClient]:
    async with build_async_http_client(timeout_seconds=5.0) as client:
        yield client


@pytest.fixture
def nls_client(test_settings: Settings, http_client: httpx.AsyncClient) -> NLSClient:
    return NLSClient(settings=test_settings, http_client=http_client)


@pytest.fixture
def nls_client_no_key(no_key_settings: Settings, http_client: httpx.AsyncClient) -> NLSClient:
    return NLSClient(settings=no_key_settings, http_client=http_client)
