"""The agent evaluation set (evals/) stays valid as tool schemas change."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("evals_run", ROOT / "evals" / "run.py")
assert _spec and _spec.loader
evals_run = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(evals_run)


def test_eval_set_has_thirty_questions_covering_every_tool() -> None:
    questions = evals_run.load_questions()
    assert len(questions) == 30
    server = evals_run.StdioServer(keep_keys=False)
    try:
        report = evals_run.check(questions, server)
    finally:
        server.close()
    assert report["problems"] == []


def test_score_accepts_alternatives_and_checks_place() -> None:
    question = {
        "id": "qx",
        "steps": [
            {
                "tool": "query_soil_fi",
                "args": {"around": {"x": 29.98, "y": 63.10, "radius_m": 500}},
            },
            {"tool": "geocode_place_fi", "args": {"query": "Koli"}, "alternatives": ["x_names"]},
        ],
    }
    near = {"tool": "query_soil_fi", "args": {"around": {"x": 29.99, "y": 63.10}}}
    far = {"tool": "query_soil_fi", "args": {"around": {"x": 25.0, "y": 60.2}}}
    alt = {"tool": "x_names", "args": {"name": "Koli"}}

    assert evals_run.score(question, [near, alt])["passed"]
    assert evals_run.score(question, [far, alt])["wrong_place"] == ["query_soil_fi"]
    assert evals_run.score(question, [near])["missing_tools"] == ["geocode_place_fi"]


def test_has_results_ignores_warning_lists() -> None:
    assert evals_run.has_results({"point": {"x": 1}, "warnings": []})
    assert not evals_run.has_results({"count": 0, "results": []})
    assert not evals_run.has_results({"results": [], "notes": ["n"]})
