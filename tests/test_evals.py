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


def test_meaning_cases_validate_and_offline_ones_pass() -> None:
    from jsonschema import Draft202012Validator

    cases = evals_run.load_meaning_cases()
    ids = [c["id"] for c in cases]
    assert len(ids) == len(set(ids))
    server = evals_run.StdioServer(keep_keys=False)
    try:
        tools = server.tools()
    finally:
        server.close()
    for case in cases:
        assert case["tool"] in tools, case["id"]
        validator = Draft202012Validator(tools[case["tool"]]["inputSchema"])
        errors = list(validator.iter_errors(case["args"]))
        assert errors == [], (case["id"], [e.message for e in errors])
    report = evals_run.meaning(cases, offline_only=True, verbose=False)
    assert report["total"] >= 3
    assert [c["failures"] for c in report["cases"] if not c["passed"]] == []


def test_assess_reads_status_distance_and_errors() -> None:
    ok = {
        "structuredContent": {
            "result_status": "found",
            "limitations": ["Searched a 500 m circle."],
            "stands": [{"distance_m": 10.0}, {"distance_m": 600.0}],
        }
    }
    failures = evals_run.assess(
        [
            {"status": ["found"]},
            {"limitation": "500 m circle"},
            {"max_distance": {"list": "stands", "max_m": 500}},
            {"sorted_by_distance": "stands"},
        ],
        ok,
    )
    assert failures == ["max_distance: stands has [600.0] beyond 500 m"]
    text = '{"error": "MISSING_API_KEY", "message": "x"}'
    error = {"isError": True, "content": [{"type": "text", "text": text}]}
    assert evals_run.assess([{"error": "MISSING_API_KEY"}], error) == []
    assert evals_run.assess([{"status": ["found"]}], error)[0].startswith("status: tool failed")
