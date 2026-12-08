"""Generated reference pages stay in step with the server, and the catalogue stays complete."""

from __future__ import annotations

from pathlib import Path

import pytest

from fi_geo_mcp.catalogue import DATASET_REFERENCE
from fi_geo_mcp.docs_gen import EXAMPLE_CALLS, render_all
from fi_geo_mcp.resources import get_sources_data
from tests.test_tool_schemas import OFFLINE_TOOLS, TOOL_INPUT_MODELS

SITE_DIR = Path(__file__).resolve().parents[1] / "site"
REGENERATE = "docker compose run --rm --no-deps fi-geo-mcp python -m fi_geo_mcp.docs_gen site"


def test_committed_reference_pages_match_generator() -> None:
    for filename, content in render_all().items():
        committed = (SITE_DIR / filename).read_text(encoding="utf-8")
        assert committed == content, f"site/{filename} is stale; run: {REGENERATE}"


@pytest.mark.parametrize("tool_name", sorted(TOOL_INPUT_MODELS))
def test_example_call_is_valid_input(tool_name: str) -> None:
    TOOL_INPUT_MODELS[tool_name].model_validate(EXAMPLE_CALLS[tool_name])


def test_every_source_has_reference_facts() -> None:
    required = {"contents", "update_cadence", "vintage", "resolution", "crs", "accuracy"}
    for source in get_sources_data()["sources"]:
        ref = source["reference"]
        assert required <= ref.keys(), source["id"]
        assert ref["docs"] and all(url.startswith("https://") for url in ref["docs"])
        assert ref["how_to_cite"], source["id"]
    assert set(DATASET_REFERENCE) == {s["id"] for s in get_sources_data()["sources"]}


def test_every_networked_tool_names_its_sources() -> None:
    used = {tool for s in get_sources_data()["sources"] for tool in s["tools"]}
    assert used == set(TOOL_INPUT_MODELS) - OFFLINE_TOOLS


def test_replay_scenarios_match_recordings() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "replay", Path(__file__).resolve().parents[1] / "examples" / "replay.py"
    )
    assert spec and spec.loader
    replay = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(replay)
    from fi_geo_mcp.docs_gen import load_recordings

    recorded = load_recordings()
    assert [r["id"] for r in recorded] == [s["id"] for s in replay.SCENARIOS]
    for scenario, rec in zip(replay.SCENARIOS, recorded, strict=True):
        assert [c[0] for c in scenario["calls"]] == [st["tool"] for st in rec["steps"]]
        for st in rec["steps"]:
            assert "provenance" in st["result"], st["tool"]
