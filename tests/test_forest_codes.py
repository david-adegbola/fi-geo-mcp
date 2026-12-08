"""Forest code labels: official lists cover the codes seen in live Metsakeskus data."""

from __future__ import annotations

import httpx
import respx

from fi_geo_mcp import forest_codes as codes
from fi_geo_mcp.clients.metsakeskus import METSAKESKUS_STAND_WFS_PATH, MetsakeskusClient
from fi_geo_mcp.config import Settings
from fi_geo_mcp.schemas.forestry import QueryForestStandsOutput
from fi_geo_mcp.tools.forestry import handle_query_forest_stands_fi

# Codes seen in a live sample of eastern Finland (December 2026).
LIVE_CODES = {
    "TREE_SPECIES": ["1", "2", "3", "4", "5", "6", "7", "9", "20", "29"],
    "FERTILITY_CLASS": ["1", "2", "3", "4", "5", "7"],
    "DEVELOPMENT_CLASS": ["02", "03", "04", "T1", "T2", "Y1"],
    "CUTTING_PURPOSE": ["1", "2", "3", "4", "5", "6"],
    "CUTTING_METHOD": ["1", "2", "3", "4", "5", "8", "9", "11", "12", "13", "14", "19", "20", "22"],
    "CUTTING_RESTRICTION": ["9"],
    "HABITAT_TYPE": [
        "530",
        "540",
        "543",
        "545",
        "570",
        "571",
        "572",
        "577",
        "578",
        "600",
        "602",
        "613",
        "614",
        "615",
        "618",
        "620",
        "623",
        "624",
        "752",
        "757",
        "797",
    ],
    "HABITAT_SUBTYPE": ["43"],
}


def test_official_lists_cover_live_codes() -> None:
    for table_name, seen in LIVE_CODES.items():
        table = getattr(codes, table_name)
        assert [c for c in seen if c not in table] == [], table_name


def test_short_lists_have_all_three_languages() -> None:
    for table in (
        codes.TREE_SPECIES,
        codes.FERTILITY_CLASS,
        codes.DEVELOPMENT_CLASS,
        codes.CUTTING_PURPOSE,
        codes.CUTTING_METHOD,
        codes.CUTTING_RESTRICTION,
    ):
        assert all(fi and en for fi, _, en in table.values())
    assert codes.DEVELOPMENT_CLASS["02"][0] == "Nuori kasvatusmetsikkö"
    assert codes.lookup(codes.TREE_SPECIES, " 2 ") == ("Kuusi", "Gran", "Norway spruce")
    assert codes.lookup(codes.TREE_SPECIES, "99") is None


async def test_stand_carries_labels_and_both_dates(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    feature = {
        "type": "Feature",
        "id": "stand.1",
        "geometry": None,
        "properties": {
            "STANDID": 1,
            "MAINTREESPECIES": 1,
            "FERTILITYCLASS": 3,
            "DEVELOPMENTCLASS": "02",
            "MEASUREMENTDATE": "2003-08-14Z",
            "TREESTANDDATE": "2027-01-01Z",
        },
    }
    respx_mock.get(
        url__startswith=f"https://avoin.metsakeskus.fi{METSAKESKUS_STAND_WFS_PATH}"
    ).mock(
        return_value=httpx.Response(200, json={"type": "FeatureCollection", "features": [feature]})
    )
    client = MetsakeskusClient(settings=Settings(), http_client=http_client)
    bbox = {
        "min_x": 640000,
        "min_y": 6990000,
        "max_x": 641000,
        "max_y": 6991000,
        "crs": "EPSG:3067",
    }
    result = await handle_query_forest_stands_fi({"bbox": bbox}, client=client)

    assert isinstance(result, QueryForestStandsOutput)
    stand = result.stands[0]
    assert stand.main_tree_species == "1"
    assert stand.main_tree_species_label is not None
    assert stand.main_tree_species_label.en == "Scots pine"
    assert stand.fertility_class_label is not None
    assert stand.fertility_class_label.fi.startswith("Tuore kangas")
    assert stand.development_class_label is not None
    assert stand.development_class_label.en == "Young thinning stand"
    assert stand.measurement_date == "2003-08-14"
    assert stand.tree_data_date == "2027-01-01"
