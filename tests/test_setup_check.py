"""Setup check: which tools are ready with the keys at hand (CLI and get_data_sources_fi)."""

from __future__ import annotations

import pytest
from pydantic import SecretStr

from fi_geo_mcp import server as server_module
from fi_geo_mcp.config import Settings
from fi_geo_mcp.server import create_server, environment_credentials
from fi_geo_mcp.setup_check import format_report, setup_report, tool_credentials
from fi_geo_mcp.toolsets import TOOLSETS, parse_toolsets

NLS_TOOLS = {
    "geocode_place_fi",
    "reverse_geocode_fi",
    "query_geographic_names_fi",
    "lookup_property_fi",
    "get_terrain_fi",
}


def test_tool_credentials_follow_the_source_catalogue() -> None:
    needs = tool_credentials()
    assert {tool for tool, cred in needs.items() if cred == "nls"} == NLS_TOOLS
    assert {tool for tool, cred in needs.items() if cred == "copernicus"} == {
        "get_vegetation_index_fi"
    }
    every_tool = {tool for names in TOOLSETS.values() for tool in names}
    assert set(needs) <= every_tool


def test_report_without_keys_lists_17_ready_and_how_to_enable_the_rest() -> None:
    report = setup_report(available={})
    assert len(report["tools_ready"]) == 17
    groups = {g["credential"]: g for g in report["tools_needing_credentials"]}
    assert set(groups["NLS API key"]["tools"]) == NLS_TOOLS
    assert groups["NLS API key"]["env_vars"] == ["NLS_API_KEY"]
    assert groups["NLS API key"]["http_headers"] == ["X-NLS-API-Key"]
    assert groups["Copernicus Data Space OAuth client"]["tools"] == ["get_vegetation_index_fi"]

    full = setup_report(available={"nls": True, "copernicus": True})
    assert len(full["tools_ready"]) == 23
    assert full["tools_needing_credentials"] == []


def test_report_separates_tools_not_loaded_by_toolsets() -> None:
    report = setup_report(
        available={"nls": True}, enabled_tools=parse_toolsets("forest", strict=True)
    )
    assert "query_soil_fi" in report["tools_not_loaded"]
    assert "query_forest_stands_fi" in report["tools_ready"]
    groups = report["tools_needing_credentials"]
    assert [g["tools"] for g in groups] == [["get_vegetation_index_fi"]]


def test_environment_credentials_need_both_copernicus_values() -> None:
    base = Settings(_env_file=None, nls_api_key=None)
    assert environment_credentials(base) == {"nls": False, "copernicus": False}
    half = base.model_copy(update={"copernicus_client_id": "id"})
    assert environment_credentials(half)["copernicus"] is False
    both = half.model_copy(update={"copernicus_client_secret": SecretStr("s")})
    assert environment_credentials(both)["copernicus"] is True


def test_cli_check_prints_readiness_and_never_the_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    secret = "do-not-print-this-key-123"
    monkeypatch.setattr(
        server_module,
        "Settings",
        lambda: Settings(_env_file=None, nls_api_key=SecretStr(secret)),
    )
    server_module.main(["--check"])
    out = capsys.readouterr().out
    assert "NLS API key: set" in out
    assert "Ready (22 tools):" in out
    assert "Need Copernicus Data Space OAuth client (1 tool):" in out
    assert secret not in out


def test_format_report_explains_how_to_add_a_key() -> None:
    text = format_report(setup_report(available={}))
    assert "Need NLS API key (5 tools):" in text
    assert "Set NLS_API_KEY in the environment (stdio)" in text
    assert "start.html#step-key" in text


async def test_get_data_sources_reports_setup_for_this_connection() -> None:
    server = create_server(Settings(_env_file=None, nls_api_key=SecretStr("k")))
    result = (await server.call_tool("get_data_sources_fi", {})).structured_content
    setup = result["setup"]
    assert set(setup["tools_ready"]) >= NLS_TOOLS
    assert [g["tools"] for g in setup["tools_needing_credentials"]] == [["get_vegetation_index_fi"]]
    assert setup["credentials"] == {
        "NLS API key": True,
        "Copernicus Data Space OAuth client": False,
    }


class _FakeRequest:
    def __init__(self, headers: dict[str, str], toolsets: str | None = None) -> None:
        self.headers = headers
        self.query_params = {"toolsets": toolsets} if toolsets else {}


def test_http_setup_counts_header_keys_and_the_fallback_only_when_enabled() -> None:
    from fi_geo_mcp.server import _connection_setup

    host = Settings(_env_file=None, nls_api_key=SecretStr("host-key"))
    no_header = _connection_setup(_FakeRequest({}), host)
    assert "geocode_place_fi" not in no_header["tools_ready"]  # host key is not shared

    with_fallback = host.model_copy(update={"nls_allow_env_key_fallback": True})
    assert "geocode_place_fi" in _connection_setup(_FakeRequest({}), with_fallback)["tools_ready"]

    own_key = _connection_setup(_FakeRequest({"x-nls-api-key": "mine"}, "forest"), host)
    assert "geocode_place_fi" in own_key["tools_ready"]
    assert "query_soil_fi" in own_key["tools_not_loaded"]
