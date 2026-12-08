"""Tests for the task prompts (slash commands)."""

from __future__ import annotations

import re

import pytest

from fi_geo_mcp import prompts
from fi_geo_mcp.config import Settings
from fi_geo_mcp.server import create_server
from tests.test_tool_schemas import TOOL_INPUT_MODELS

PROMPTS = {
    "site_spatial_brief_fi": {"location": "Koli", "radius_km": "1"},
    "plot_screening_fi": {"location": "60.1694, 24.9526", "radius_m": "300"},
    "forest_check_fi": {"location": "Koli", "radius_m": "800"},
    "flood_soil_check_fi": {"location": "Pori", "radius_m": "300"},
    "property_map_fi": {"property_id": "49-452-2-1321"},
}


async def test_all_prompts_listed_with_descriptions() -> None:
    server = create_server(Settings(nls_api_key=None))
    listed = {p.name: p for p in await server.list_prompts()}
    assert set(PROMPTS) <= set(listed)
    for name in PROMPTS:
        assert listed[name].description, name


@pytest.mark.parametrize(("name", "arguments"), PROMPTS.items())
async def test_prompt_renders_and_names_only_real_tools(name: str, arguments: dict) -> None:
    server = create_server(Settings(nls_api_key=None))
    result = await server.get_prompt(name, arguments)
    text = " ".join(m.content.text for m in result.messages)
    assert next(iter(arguments.values())) in text
    named = set(re.findall(r"\b[a-z_]+_fi\b", text))
    assert named, name
    assert named <= set(TOOL_INPUT_MODELS), named - set(TOOL_INPUT_MODELS)
    assert "attribution" in text


@pytest.mark.parametrize(("given", "expected"), [(300, "300 m"), (99999, "5000 m"), (0, "1 m")])
def test_radius_is_clamped_to_area_tool_limits(given: float, expected: str) -> None:
    assert expected in prompts.plot_screening("Koli", given)
