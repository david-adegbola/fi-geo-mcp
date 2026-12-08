"""Published MCP tool input schemas must match the Pydantic models the handlers enforce."""

from __future__ import annotations

from typing import Any

import pytest
import pytest_asyncio
from pydantic import BaseModel

from fi_geo_mcp.config import Settings
from fi_geo_mcp.schemas.common import NoInput
from fi_geo_mcp.schemas.constraints import GetSiteConstraintsInput
from fi_geo_mcp.schemas.crs import TransformCoordinatesInput
from fi_geo_mcp.schemas.datasets import SearchDatasetsInput
from fi_geo_mcp.schemas.environment import QueryProtectedAreasInput
from fi_geo_mcp.schemas.forest_inventory import GetForestInventoryInput
from fi_geo_mcp.schemas.forestry import (
    QueryForestStandsInput,
    QueryHarvestNoticesInput,
    QueryKeyHabitatsInput,
)
from fi_geo_mcp.schemas.geocoding import GeocodePlaceInput, ReverseGeocodeInput
from fi_geo_mcp.schemas.geographic_names import QueryGeographicNamesInput
from fi_geo_mcp.schemas.geoprocessing import RunGeoOperationInput
from fi_geo_mcp.schemas.heritage import QueryHeritageSitesInput
from fi_geo_mcp.schemas.hydrology import QueryGroundwaterFloodInput
from fi_geo_mcp.schemas.output import ExportInput, RenderMapInput
from fi_geo_mcp.schemas.property import LookupPropertyInput
from fi_geo_mcp.schemas.soil import QuerySoilInput
from fi_geo_mcp.schemas.terrain import GetTerrainInput
from fi_geo_mcp.schemas.vegetation import GetVegetationIndexInput
from fi_geo_mcp.schemas.weather import GetGroundConditionsInput
from fi_geo_mcp.server import create_server

pytestmark = pytest.mark.asyncio(loop_scope="module")

TOOL_INPUT_MODELS: dict[str, type[BaseModel]] = {
    "transform_coordinates": TransformCoordinatesInput,
    "geocode_place_fi": GeocodePlaceInput,
    "reverse_geocode_fi": ReverseGeocodeInput,
    "query_geographic_names_fi": QueryGeographicNamesInput,
    "query_forest_stands_fi": QueryForestStandsInput,
    "query_protected_areas_fi": QueryProtectedAreasInput,
    "get_crs_reference_fi": NoInput,
    "query_harvest_notices_fi": QueryHarvestNoticesInput,
    "query_key_habitats_fi": QueryKeyHabitatsInput,
    "query_heritage_sites_fi": QueryHeritageSitesInput,
    "get_ground_conditions_fi": GetGroundConditionsInput,
    "search_datasets_fi": SearchDatasetsInput,
    "query_soil_fi": QuerySoilInput,
    "query_groundwater_flood_fi": QueryGroundwaterFloodInput,
    "get_site_constraints_fi": GetSiteConstraintsInput,
    "run_geo_operation_fi": RunGeoOperationInput,
    "render_map_fi": RenderMapInput,
    "export_fi": ExportInput,
    "get_vegetation_index_fi": GetVegetationIndexInput,
    "get_forest_inventory_fi": GetForestInventoryInput,
    "lookup_property_fi": LookupPropertyInput,
    "get_terrain_fi": GetTerrainInput,
    "get_data_sources_fi": NoInput,
}

# Tools that never call an upstream API (openWorldHint=False).
OFFLINE_TOOLS = {
    "transform_coordinates",
    "get_crs_reference_fi",
    "get_data_sources_fi",
    "run_geo_operation_fi",
    "render_map_fi",
    "export_fi",
}


def _without_titles(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _without_titles(v) for k, v in value.items() if k != "title"}
    if isinstance(value, list):
        return [_without_titles(v) for v in value]
    return value


@pytest_asyncio.fixture(scope="module", loop_scope="module")
async def published_tools() -> dict[str, dict[str, Any]]:
    server = create_server(Settings(_env_file=None))
    return {tool.name: tool.input_schema for tool in await server.list_tools()}


async def test_every_tool_has_a_registered_input_model(
    published_tools: dict[str, dict[str, Any]],
) -> None:
    assert set(published_tools) == set(TOOL_INPUT_MODELS)


@pytest.mark.parametrize("tool_name", sorted(TOOL_INPUT_MODELS))
async def test_published_parameters_match_input_model(
    tool_name: str, published_tools: dict[str, dict[str, Any]]
) -> None:
    published = published_tools[tool_name]
    expected = TOOL_INPUT_MODELS[tool_name].model_json_schema()
    properties = dict(published["properties"])
    # Added by the server to every networked tool; tested in test_provenance.py.
    properties.pop("response_format", None)

    assert _without_titles(properties) == _without_titles(expected["properties"])
    assert sorted(published.get("required", [])) == sorted(expected.get("required", []))


@pytest.mark.parametrize(
    ("tool_name", "maximum"),
    [
        ("geocode_place_fi", 25),
        ("reverse_geocode_fi", 10),
        ("query_geographic_names_fi", 25),
        ("query_forest_stands_fi", 25),
        ("query_protected_areas_fi", 25),
        ("query_harvest_notices_fi", 25),
        ("query_key_habitats_fi", 25),
        ("query_heritage_sites_fi", 25),
        ("search_datasets_fi", 25),
        ("query_soil_fi", 25),
        ("query_groundwater_flood_fi", 25),
        ("get_site_constraints_fi", 10),
    ],
)
async def test_limit_caps_are_advertised(
    tool_name: str, maximum: int, published_tools: dict[str, dict[str, Any]]
) -> None:
    limit = published_tools[tool_name]["properties"]["limit"]
    assert limit["minimum"] == 1
    assert limit["maximum"] == maximum
    assert limit["description"]
