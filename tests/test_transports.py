"""End-to-end transport tests for stdio hygiene, streamable-http, /health, and X-NLS-API-Key."""

from __future__ import annotations

import asyncio
import base64
import json
import sys
from pathlib import Path

import httpx
import respx
from pydantic import SecretStr

from fi_geo_mcp import __version__
from fi_geo_mcp.clients.nls import GEOCODING_SEARCH_PATH
from fi_geo_mcp.config import Settings
from fi_geo_mcp.server import build_cli_parser, create_server
from tests.conftest import TEST_BASE_URL
from tests.test_tool_schemas import TOOL_INPUT_MODELS

SEARCH_URL = f"{TEST_BASE_URL}{GEOCODING_SEARCH_PATH}"

MCP_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
}


def test_cli_parser_flags() -> None:
    parser = build_cli_parser()
    args = parser.parse_args(
        [
            "--transport",
            "streamable-http",
            "--host",
            "127.0.0.1",
            "--port",
            "9000",
            "--allow-env-key-fallback",
        ]
    )
    assert args.transport == "streamable-http"
    assert args.host == "127.0.0.1"
    assert args.port == 9000
    assert args.allow_env_key_fallback is True


async def test_stdio_zero_stdout_pollution_and_tool_invocation() -> None:
    """Spawn fi-geo-mcp over stdio and assert zero non-JSON-RPC output on stdout."""
    proc = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "fi_geo_mcp.server",
        "--transport",
        "stdio",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        # tools/list is a single JSON-RPC line larger than asyncio's 64 KiB default.
        limit=4 * 1024 * 1024,
    )
    assert proc.stdin is not None and proc.stdout is not None and proc.stderr is not None

    async def send(msg: dict) -> None:
        proc.stdin.write((json.dumps(msg) + "\n").encode("utf-8"))
        await proc.stdin.drain()

    async def recv_json() -> dict:
        line = await asyncio.wait_for(proc.stdout.readline(), timeout=10.0)
        assert line, "Unexpected EOF on stdio stdout"
        return json.loads(line.decode("utf-8"))

    # 1. Initialize handshake
    await send(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "pytest-stdio", "version": "1.0"},
            },
        }
    )
    init_frame = await recv_json()
    assert init_frame["id"] == 1
    assert init_frame["result"]["serverInfo"]["name"] == "fi-geo-mcp"
    assert init_frame["result"]["serverInfo"]["version"] == __version__

    await send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    # 2. Tool discovery (tools/list)
    await send({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    list_frame = await recv_json()
    assert list_frame["id"] == 2
    tool_names = {t["name"] for t in list_frame["result"]["tools"]}
    assert "transform_coordinates" in tool_names
    assert "query_forest_stands_fi" in tool_names
    assert "query_protected_areas_fi" in tool_names

    # 3. Tool invocation (tools/call)
    await send(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "transform_coordinates",
                "arguments": {
                    "source_crs": "EPSG:4326",
                    "target_crs": "EPSG:3067",
                    "point": {"x": 24.952548, "y": 60.16952},
                },
            },
        }
    )
    call_frame = await recv_json()
    assert call_frame["id"] == 3
    call_result = call_frame["result"]
    assert call_result.get("isError") is not True
    structured = call_result["structuredContent"]
    assert structured["within_finland_bounds"] is True
    assert 385_000 < structured["point"]["x"] < 387_000

    # Close stdin and confirm zero trailing non-JSON pollution on stdout + logs on stderr
    proc.stdin.close()
    remaining_stdout, stderr_bytes = await asyncio.wait_for(proc.communicate(), timeout=10.0)
    assert proc.returncode == 0, f"stdio exited {proc.returncode}: {stderr_bytes.decode()}"
    assert remaining_stdout.strip() == b""
    assert "Starting fi-geo-mcp server" in stderr_bytes.decode("utf-8")


async def test_streamable_http_health_tools_list_and_call() -> None:
    """Verify /health, tools/list, and tools/call over stateless streamable-http."""
    server = create_server(
        Settings(
            nls_api_key=None,
            mcp_transport="streamable-http",
            mcp_allowed_hosts=["test"],
            mcp_allowed_origins=["https://client.example"],
        )
    )
    app = server.streamable_http_app()

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        health = await client.get("/health")
        assert health.status_code == 200
        body = health.json()
        assert body["status"] == "ok"
        assert body["service"] == "fi-geo-mcp"

        list_resp = await client.post(
            "/mcp",
            headers={**MCP_HEADERS, "Origin": "https://client.example"},
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        assert list_resp.status_code == 200
        tools = {t["name"] for t in list_resp.json()["result"]["tools"]}
        assert tools == set(TOOL_INPUT_MODELS)

        call_resp = await client.post(
            "/mcp",
            headers=MCP_HEADERS,
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "transform_coordinates",
                    "arguments": {
                        "source_crs": "EPSG:4326",
                        "target_crs": "EPSG:3067",
                        "point": {"x": 29.7636, "y": 62.601},
                    },
                },
            },
        )
        assert call_resp.status_code == 200
        result = call_resp.json()["result"]
        assert result.get("isError") is not True
        assert result["structuredContent"]["within_finland_bounds"] is True


async def test_streamable_http_per_request_header_key_isolation(
    respx_mock: respx.MockRouter,
) -> None:
    """Verify X-NLS-API-Key passthrough and host-key protection across HTTP clients."""
    server = create_server(
        Settings(
            nls_api_key=SecretStr("host-server-key"),
            nls_allow_env_key_fallback=False,
            mcp_transport="streamable-http",
            mcp_allowed_hosts=["test"],
        )
    )
    app = server.streamable_http_app()
    respx_mock.route(host="test").pass_through()
    nls_route = respx_mock.get(url__startswith=SEARCH_URL).mock(
        return_value=httpx.Response(200, json={"type": "FeatureCollection", "features": []})
    )

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        # 1. Without X-NLS-API-Key header and fallback disabled -> MISSING_API_KEY (host key safe)
        no_key_resp = await client.post(
            "/mcp",
            headers=MCP_HEADERS,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "geocode_place_fi", "arguments": {"query": "Joensuu"}},
            },
        )
        assert no_key_resp.status_code == 200
        no_key_res = no_key_resp.json()["result"]
        assert no_key_res["isError"] is True
        assert "MISSING_API_KEY" in no_key_res["content"][0]["text"]
        assert not nls_route.called

        # 2. Client A passes its own X-NLS-API-Key
        resp_a = await client.post(
            "/mcp",
            headers={**MCP_HEADERS, "X-NLS-API-Key": "client-a-key"},
            json={
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "geocode_place_fi",
                    "arguments": {
                        "query": "Joensuu",
                        "region": "Pohjois-Karjala",
                        "bbox": {
                            "min_x": 29.4,
                            "min_y": 62.4,
                            "max_x": 30.1,
                            "max_y": 62.8,
                            "crs": "EPSG:4326",
                        },
                        "near": {"lon": 29.7636, "lat": 62.601},
                    },
                },
            },
        )
        assert resp_a.status_code == 200
        assert resp_a.json()["result"].get("isError") is not True
        expected_a = base64.b64encode(b"client-a-key:").decode()
        assert nls_route.calls.last.request.headers["Authorization"] == f"Basic {expected_a}"
        assert nls_route.calls.last.request.url.params["text"] == "Joensuu, Pohjois-Karjala"
        assert nls_route.calls.last.request.url.params["focus.point.lon"] == "29.7636"

        # 3. Client B passes its own X-NLS-API-Key (zero cross-request state leakage)
        resp_b = await client.post(
            "/mcp",
            headers={**MCP_HEADERS, "X-NLS-API-Key": "client-b-key"},
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "geocode_place_fi", "arguments": {"query": "Helsinki"}},
            },
        )
        assert resp_b.status_code == 200
        assert resp_b.json()["result"].get("isError") is not True
        expected_b = base64.b64encode(b"client-b-key:").decode()
        assert nls_route.calls.last.request.headers["Authorization"] == f"Basic {expected_b}"


async def test_streamable_http_rejects_untrusted_host_and_origin() -> None:
    server = create_server(
        Settings(
            mcp_transport="streamable-http",
            mcp_allowed_hosts=["test"],
            mcp_allowed_origins=["https://client.example"],
        )
    )
    app = server.streamable_http_app()

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        mcp_request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/list",
            "params": {},
        }
        bad_origin = await client.post(
            "/mcp",
            headers={**MCP_HEADERS, "Origin": "https://evil.example"},
            json=mcp_request,
        )
        assert bad_origin.status_code == 403

        bad_host = await client.post(
            "/mcp",
            headers={**MCP_HEADERS, "Host": "evil.example"},
            json=mcp_request,
        )
        assert bad_host.status_code == 421


async def test_streamable_http_serves_handshake_and_stateless_protocol_versions() -> None:
    """Older clients (initialize handshake) and 2026-07-28 clients (no handshake) both work."""
    server = create_server(
        Settings(nls_api_key=None, mcp_transport="streamable-http", mcp_allowed_hosts=["test"])
    )
    app = server.streamable_http_app()
    call = {
        "name": "transform_coordinates",
        "arguments": {
            "source_crs": "EPSG:4326",
            "target_crs": "EPSG:3067",
            "point": {"x": 25.0, "y": 62.0},
        },
    }

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        for version in ("2025-06-18", "2025-11-25"):
            init = await client.post(
                "/mcp",
                headers=MCP_HEADERS,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "initialize",
                    "params": {
                        "protocolVersion": version,
                        "capabilities": {},
                        "clientInfo": {"name": "legacy-client", "version": "1.0"},
                    },
                },
            )
            assert init.status_code == 200, init.text
            assert init.json()["result"]["protocolVersion"] == version
            assert "mcp-session-id" not in init.headers  # stateless server
            legacy_call = await client.post(
                "/mcp",
                headers={**MCP_HEADERS, "MCP-Protocol-Version": version},
                json={"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": call},
            )
            assert legacy_call.status_code == 200, legacy_call.text
            assert legacy_call.json()["result"]["structuredContent"]["within_finland_bounds"]

        modern_meta = {
            "io.modelcontextprotocol/protocolVersion": "2026-07-28",
            "io.modelcontextprotocol/clientInfo": {"name": "modern-client", "version": "1.0"},
            "io.modelcontextprotocol/clientCapabilities": {},
        }
        modern = await client.post(
            "/mcp",
            headers={
                **MCP_HEADERS,
                "MCP-Protocol-Version": "2026-07-28",
                "Mcp-Method": "tools/call",
                "Mcp-Name": "transform_coordinates",
            },
            json={
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {**call, "_meta": modern_meta},
            },
        )
        assert modern.status_code == 200, modern.text
        assert "mcp-session-id" not in modern.headers
        assert modern.json()["result"]["structuredContent"]["within_finland_bounds"] is True


def test_http_binds_to_loopback_unless_told_otherwise(monkeypatch) -> None:
    monkeypatch.delenv("MCP_HOST", raising=False)
    assert Settings(_env_file=None).mcp_host == "127.0.0.1"
    dockerfile = (Path(__file__).resolve().parents[1] / "Dockerfile").read_text()
    assert "MCP_HOST=0.0.0.0" in dockerfile  # containers must still publish the port
