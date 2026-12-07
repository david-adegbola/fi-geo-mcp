"""Mocked HTTP tests for NLSClient: auth header, error mapping, and secret redaction."""

from __future__ import annotations

import base64
import logging

import httpx
import pytest
import respx

from fi_geo_mcp.clients.base import MAX_UPSTREAM_RESPONSE_BYTES
from fi_geo_mcp.clients.nls import GEOCODING_SEARCH_PATH, NLSClient
from fi_geo_mcp.config import SecretRedactingFilter
from fi_geo_mcp.errors import (
    MissingApiKeyError,
    UpstreamAuthError,
    UpstreamHttpError,
    UpstreamParseError,
    UpstreamRateLimitError,
    UpstreamResponseTooLargeError,
    UpstreamTimeoutError,
    redact_secrets,
)
from tests.conftest import TEST_API_KEY, TEST_BASE_URL

SEARCH_URL = f"{TEST_BASE_URL}{GEOCODING_SEARCH_PATH}"


async def test_basic_auth_header_and_no_query_api_key(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    expected_token = base64.b64encode(f"{TEST_API_KEY}:".encode()).decode()
    route = respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(200, json={"type": "FeatureCollection", "features": []})
    )

    await nls_client.geocode_search(query="Joensuu")

    assert route.called
    request = route.calls.last.request
    assert request.headers["Authorization"] == f"Basic {expected_token}"
    assert "api-key" not in str(request.url)
    assert TEST_API_KEY not in str(request.url)


async def test_missing_api_key_raises_without_network(nls_client_no_key: NLSClient) -> None:
    with pytest.raises(MissingApiKeyError) as exc_info:
        await nls_client_no_key.geocode_search(query="Helsinki")
    assert "NLS_API_KEY" in exc_info.value.message


@pytest.mark.parametrize("status_code", [401, 403])
async def test_auth_errors_mapped(
    nls_client: NLSClient, respx_mock: respx.MockRouter, status_code: int
) -> None:
    respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(status_code, text="Unauthorized")
    )
    with pytest.raises(UpstreamAuthError) as exc_info:
        await nls_client.geocode_search(query="Helsinki")
    assert exc_info.value.code == "UPSTREAM_AUTH_ERROR"
    assert exc_info.value.details == {"upstream_status": status_code}


async def test_rate_limit_with_retry_after(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(429, headers={"Retry-After": "30"}, text="Too Many Requests")
    )
    with pytest.raises(UpstreamRateLimitError) as exc_info:
        await nls_client.geocode_search(query="Helsinki")
    assert exc_info.value.code == "UPSTREAM_RATE_LIMITED"
    assert exc_info.value.details == {"upstream_status": 429, "retry_after_seconds": 30}


async def test_rate_limit_without_retry_after(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(429, text="Too Many Requests")
    )
    with pytest.raises(UpstreamRateLimitError) as exc_info:
        await nls_client.geocode_search(query="Helsinki")
    assert exc_info.value.details == {"upstream_status": 429, "retry_after_seconds": None}


@pytest.mark.parametrize("status_code", [500, 503])
async def test_server_errors_mapped(
    nls_client: NLSClient, respx_mock: respx.MockRouter, status_code: int
) -> None:
    respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(status_code, text="Server Error")
    )
    with pytest.raises(UpstreamHttpError) as exc_info:
        await nls_client.geocode_search(query="Helsinki")
    assert exc_info.value.code == "UPSTREAM_HTTP_ERROR"
    assert exc_info.value.details is not None
    assert exc_info.value.details["upstream_status"] == status_code


async def test_timeout_mapped(nls_client: NLSClient, respx_mock: respx.MockRouter) -> None:
    respx_mock.get(url__startswith=SEARCH_URL).mock(side_effect=httpx.ReadTimeout("timed out"))
    with pytest.raises(UpstreamTimeoutError) as exc_info:
        await nls_client.geocode_search(query="Helsinki")
    assert exc_info.value.code == "UPSTREAM_TIMEOUT"


async def test_invalid_json_mapped(nls_client: NLSClient, respx_mock: respx.MockRouter) -> None:
    respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(200, text="<html>Not JSON</html>")
    )
    with pytest.raises(UpstreamParseError) as exc_info:
        await nls_client.geocode_search(query="Helsinki")
    assert exc_info.value.code == "UPSTREAM_PARSE_ERROR"


async def test_declared_oversized_response_rejected_before_reading(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(
            200,
            headers={"Content-Length": str(MAX_UPSTREAM_RESPONSE_BYTES + 1)},
            stream=httpx.ByteStream(b""),
        )
    )

    with pytest.raises(UpstreamResponseTooLargeError) as exc_info:
        await nls_client.geocode_search(query="Helsinki")

    assert exc_info.value.code == "UPSTREAM_RESPONSE_TOO_LARGE"
    assert exc_info.value.details == {
        "operation": "nls_geocode_search",
        "max_bytes": MAX_UPSTREAM_RESPONSE_BYTES,
    }


async def test_oversized_streamed_response_rejected(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    body = b"x" * (MAX_UPSTREAM_RESPONSE_BYTES + 1)
    respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(
            200,
            headers={"Content-Type": "application/json"},
            stream=httpx.ByteStream(body),
        )
    )

    with pytest.raises(UpstreamResponseTooLargeError) as exc_info:
        await nls_client.geocode_search(query="Helsinki")

    assert exc_info.value.code == "UPSTREAM_RESPONSE_TOO_LARGE"


async def test_secret_redacted_from_httpx_error_and_logs(
    nls_client: NLSClient, respx_mock: respx.MockRouter
) -> None:
    leaked_msg = (
        f"Failed GET https://example.fi/?api-key={TEST_API_KEY} "
        f"Authorization: Basic abc123secret ({TEST_API_KEY})"
    )
    respx_mock.get(url__startswith=SEARCH_URL).mock(side_effect=httpx.ConnectError(leaked_msg))

    with pytest.raises(UpstreamHttpError) as exc_info:
        await nls_client.geocode_search(query="Helsinki")

    resp = exc_info.value.to_response(TEST_API_KEY)
    assert TEST_API_KEY not in resp.message
    assert "abc123secret" not in resp.message
    assert "[REDACTED]" in resp.message

    redacting_filter = SecretRedactingFilter(TEST_API_KEY)
    record = logging.LogRecord(
        name="fi_geo_mcp",
        level=logging.ERROR,
        pathname=__file__,
        lineno=1,
        msg="Error with %s",
        args=(leaked_msg,),
        exc_info=None,
    )
    redacting_filter.filter(record)
    rendered = record.getMessage()
    assert TEST_API_KEY not in rendered
    assert "abc123secret" not in rendered
    assert TEST_API_KEY not in redact_secrets(leaked_msg, TEST_API_KEY)
