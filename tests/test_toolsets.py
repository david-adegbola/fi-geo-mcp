"""Toolsets: server-wide FI_GEO_TOOLSETS and per-connection ?toolsets= filtering."""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from starlette.datastructures import QueryParams

from fi_geo_mcp.config import Settings
from fi_geo_mcp.server import create_server
from fi_geo_mcp.toolsets import TOOLSETS, parse_toolsets
from tests.test_tool_schemas import TOOL_INPUT_MODELS


def test_every_tool_is_in_exactly_one_toolset() -> None:
    names = [tool for tools in TOOLSETS.values() for tool in tools]
    assert len(names) == len(set(names))
    assert set(names) == set(TOOL_INPUT_MODELS)


@pytest.mark.parametrize("value", [None, "", "all", "forest,all"])
def test_unset_or_all_means_every_tool(value: str | None) -> None:
    assert parse_toolsets(value, strict=True) is None


def test_core_is_always_included() -> None:
    enabled = parse_toolsets(" Forest ", strict=True)
    assert enabled == frozenset(TOOLSETS["core"] + TOOLSETS["forest"])


def test_unknown_toolset_is_an_error_at_startup_but_ignored_in_urls() -> None:
    with pytest.raises(ValueError, match="Unknown toolset"):
        parse_toolsets("forest,weather", strict=True)
    assert parse_toolsets("forest,weather", strict=False) == parse_toolsets("forest", strict=True)


async def test_server_wide_setting_registers_only_selected_tools() -> None:
    server = create_server(Settings(nls_api_key=None, fi_geo_toolsets="property"))
    names = {tool.name for tool in await server.list_tools()}
    assert names == set(TOOLSETS["core"] + TOOLSETS["property"])


async def test_bad_server_setting_fails_fast() -> None:
    with pytest.raises(ValueError, match="Unknown toolset"):
        create_server(Settings(nls_api_key=None, fi_geo_toolsets="everything"))


def _ctx(query: str | None) -> SimpleNamespace:
    request = None if query is None else SimpleNamespace(query_params=QueryParams(query))
    return SimpleNamespace(request=request)


async def test_connection_toolsets_filter_list_and_block_hidden_calls() -> None:
    server = create_server(Settings(nls_api_key=None))
    listed = await server._handle_list_tools(_ctx("toolsets=forest"), None)
    assert {t.name for t in listed.tools} == set(TOOLSETS["core"] + TOOLSETS["forest"])

    blocked = await server._handle_call_tool(
        _ctx("toolsets=forest"), SimpleNamespace(name="lookup_property_fi", arguments={})
    )
    assert blocked.is_error is True
    assert "not in the toolsets" in blocked.content[0].text


async def test_stdio_and_plain_urls_list_every_tool() -> None:
    server = create_server(Settings(nls_api_key=None))
    for ctx in (_ctx(None), _ctx("")):
        listed = await server._handle_list_tools(ctx, None)
        assert len(listed.tools) == len(TOOL_INPUT_MODELS)


def test_json_answers_are_sent_compact_and_other_text_is_untouched() -> None:
    import json

    from mcp.types import CallToolResult, TextContent

    from fi_geo_mcp.server import _compact_json_text

    data = {"name": "Senaatintori", "items": [1, 2], "note": "ääkköset"}
    result = CallToolResult(
        content=[
            TextContent(type="text", text=json.dumps(data, indent=2, ensure_ascii=False)),
            TextContent(type="text", text="Upstream timed out."),
        ],
        structured_content=data,
    )
    out = _compact_json_text(result)
    assert out.content[0].text == '{"name":"Senaatintori","items":[1,2],"note":"ääkköset"}'
    assert json.loads(out.content[0].text) == data
    assert out.content[1].text == "Upstream timed out."
    assert out.structured_content == data
