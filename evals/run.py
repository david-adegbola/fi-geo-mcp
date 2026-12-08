"""Agent evaluation set for fi-geo-mcp: 30 realistic questions with the tool calls they need.

    docker compose run --rm --no-deps -T fi-geo-mcp python evals/run.py check
    docker compose run --rm --no-deps -T fi-geo-mcp python evals/run.py live
    docker compose run --rm --no-deps -T fi-geo-mcp python evals/run.py meaning
    docker compose run --rm --no-deps -T fi-geo-mcp sh -c \
        "pip install -q 'anthropic>=1,<2' && python evals/run.py agent"

check  Offline. Every reference call validates against the tool's published input schema,
       every tool is covered by at least one question, and the offline tools run. Also part
       of `make check` (tests/test_evals.py), so a schema change that breaks a question fails CI.
live   Runs every reference call against the real providers and reports which fail or come
       back empty. Steps marked `needs` are skipped when that key is not in the environment.
meaning Runs evals/meaning.json: calls whose answers must say the right thing (status, limitations,
       distances, labels, missing-key errors). --offline runs only the cases that need no
       network; those also run in `make check`.
agent  Gives each question to Claude with the server's tools and scores whether it called the
       expected tools near the expected place. Needs ANTHROPIC_API_KEY (or an `ant auth login`
       profile); costs API credits.

Results go to evals/results/<version>-<mode>.json. See evals/README.md.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

EVALS_DIR = Path(__file__).resolve().parent
QUESTIONS_FILE = EVALS_DIR / "questions.json"
MEANING_FILE = EVALS_DIR / "meaning.json"
RESULTS_DIR = EVALS_DIR / "results"
DEFAULT_TOLERANCE_KM = 2.0
META_LISTS = {"warnings", "notes", "limitations", "truncated_categories"}  # describe, not data
KEY_ENV = {"nls": "NLS_API_KEY", "copernicus": "COPERNICUS_CLIENT_ID"}
SYSTEM_PROMPT = (
    "You help people answer questions about places in Finland. Use the tools when they help, "
    "then answer briefly and say which sources you used."
)


class StdioServer:
    """Minimal MCP client: newline-delimited JSON-RPC over the server's stdin/stdout."""

    def __init__(self, *, keep_keys: bool) -> None:
        # The MCP server never needs the model provider's key.
        env = {k: v for k, v in os.environ.items() if k not in LLM_KEY_ENV}
        if not keep_keys:
            for name in KEY_ENV.values():
                env.pop(name, None)
        self._proc = subprocess.Popen(
            [sys.executable, "-m", "fi_geo_mcp.server", "--transport", "stdio"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            env=env,
            # Settings also reads .env files from the working directory: start elsewhere.
            cwd=None if keep_keys else tempfile.gettempdir(),
        )
        self._next_id = 0
        self.request(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "fi-geo-mcp-evals", "version": "1"},
            },
        )
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _send(self, message: dict[str, Any]) -> None:
        assert self._proc.stdin is not None
        self._proc.stdin.write(json.dumps(message) + "\n")
        self._proc.stdin.flush()

    def request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self._next_id += 1
        self._send({"jsonrpc": "2.0", "id": self._next_id, "method": method, "params": params})
        assert self._proc.stdout is not None
        while True:
            message = json.loads(self._proc.stdout.readline())
            if message.get("id") == self._next_id:
                if "error" in message:
                    raise RuntimeError(message["error"])
                return message["result"]

    def tools(self) -> dict[str, dict[str, Any]]:
        return {tool["name"]: tool for tool in self.request("tools/list", {})["tools"]}

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        return self.request("tools/call", {"name": name, "arguments": arguments})

    def close(self) -> None:
        self._proc.terminate()
        self._proc.wait(timeout=10)


def load_questions() -> list[dict[str, Any]]:
    return json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))["questions"]


def server_version() -> str:
    from fi_geo_mcp import __version__

    return __version__


def result_text(result: dict[str, Any]) -> str:
    return "\n".join(
        c.get("text", "") for c in result.get("content", []) if c.get("type") == "text"
    )


def has_results(structured: dict[str, Any] | None) -> bool:
    """True when a tool answer holds data: `count` > 0, a non-empty data list, or any answer."""
    if not structured:
        return False
    if isinstance(structured.get("count"), int):
        return structured["count"] > 0
    lists = [v for k, v in structured.items() if isinstance(v, list) and k not in META_LISTS]
    return any(lists) if lists else True


def point_of(args: dict[str, Any]) -> tuple[float, float] | None:
    """The WGS84 location a call is about, if it names one."""
    candidates = [args, args.get("around"), args.get("point"), args.get("near")]
    for c in candidates:
        if isinstance(c, dict) and isinstance(c.get("x"), int | float) and "y" in c:
            if c.get("crs", "EPSG:4326") == "EPSG:4326":
                return float(c["x"]), float(c["y"])
            return None
    bbox = args.get("bbox")
    if isinstance(bbox, dict) and bbox.get("crs", "EPSG:4326") == "EPSG:4326":
        return (bbox["min_x"] + bbox["max_x"]) / 2, (bbox["min_y"] + bbox["max_y"]) / 2
    return None


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lon1, lat1, lon2, lat2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def check(questions: list[dict[str, Any]], server: StdioServer) -> dict[str, Any]:
    tools = server.tools()
    problems: list[str] = []
    covered: set[str] = set()
    ids = [q["id"] for q in questions]
    if len(ids) != len(set(ids)):
        problems.append("duplicate question ids")
    offline = {
        n for n, t in tools.items() if t.get("annotations", {}).get("openWorldHint") is False
    }
    ran_offline = 0
    for q in questions:
        for step in q["steps"]:
            name = step["tool"]
            covered.add(name)
            for alt in step.get("alternatives", []):
                if alt not in tools:
                    problems.append(f"{q['id']}: unknown alternative tool {alt}")
            if name not in tools:
                problems.append(f"{q['id']}: unknown tool {name}")
                continue
            validator = Draft202012Validator(tools[name]["inputSchema"])
            for error in validator.iter_errors(step["args"]):
                problems.append(f"{q['id']} {name}: {error.message}")
            if name in offline:
                result = server.call(name, step["args"])
                ran_offline += 1
                if result.get("isError"):
                    problems.append(f"{q['id']} {name} failed: {result_text(result)[:200]}")
    uncovered = sorted(set(tools) - covered)
    problems += [f"tool not covered by any question: {name}" for name in uncovered]
    return {
        "question_count": len(questions),
        "tools": len(tools),
        "offline_calls_run": ran_offline,
        "problems": problems,
    }


def live(questions: list[dict[str, Any]], server: StdioServer) -> dict[str, Any]:
    rows = []
    for q in questions:
        for step in q["steps"]:
            need = step.get("needs")
            if need and not os.environ.get(KEY_ENV[need]):
                rows.append(
                    {"id": q["id"], "tool": step["tool"], "status": f"skipped (no {need} key)"}
                )
                continue
            started = time.monotonic()
            result = server.call(step["tool"], step["args"])
            seconds = round(time.monotonic() - started, 2)
            if result.get("isError"):
                status, detail = "error", result_text(result)[:300]
            elif not has_results(result.get("structuredContent")):
                status, detail = "empty", ""
            else:
                status, detail = "ok", ""
            rows.append(
                {
                    "id": q["id"],
                    "tool": step["tool"],
                    "status": status,
                    "seconds": seconds,
                    "detail": detail,
                }
            )
            print(
                f"{q['id']} {step['tool']:28} {status:6} {seconds:6.2f}s {detail[:80]}", flush=True
            )
    counts: dict[str, int] = {}
    for row in rows:
        key = row["status"].split(" ")[0]
        counts[key] = counts.get(key, 0) + 1
    return {"counts": counts, "steps": rows}


def load_meaning_cases() -> list[dict[str, Any]]:
    return json.loads(MEANING_FILE.read_text(encoding="utf-8"))["cases"]


_MISSING = object()


def get_path(data: Any, path: str) -> Any:
    """Follow a dotted path through dicts; _MISSING when any step is absent."""
    for part in path.split("."):
        if not isinstance(data, dict) or part not in data:
            return _MISSING
        data = data[part]
    return data


def error_code(result: dict[str, Any]) -> str | None:
    """The ToolErrorResponse code inside an isError result's text, if any."""
    text = result_text(result)
    start = text.find("{")
    if start < 0:
        return None
    try:
        return json.loads(text[start:]).get("error")
    except (json.JSONDecodeError, AttributeError):
        return None


def assess(expect: list[dict[str, Any]], result: dict[str, Any]) -> list[str]:
    """Check one tool result against a case's `expect` list; returns the failures."""
    failures: list[str] = []
    data = result.get("structuredContent") or {}
    is_error = bool(result.get("isError"))
    for check_ in expect:
        ((kind, arg),) = check_.items()
        if kind == "error":
            got = error_code(result) if is_error else None
            if got != arg:
                failures.append(f"error: expected {arg}, got {got or 'a normal answer'}")
            continue
        if is_error:
            failures.append(f"{kind}: tool failed: {result_text(result)[:160]}")
            break
        if kind == "status":
            if data.get("result_status") not in arg:
                failures.append(f"status: {data.get('result_status')} not in {arg}")
        elif kind == "limitation":
            if not any(arg in note for note in data.get("limitations", [])):
                failures.append(f"limitation: none mentions {arg!r}")
        elif kind == "equals":
            got = get_path(data, arg["path"])
            if got != arg["value"]:
                got_text = "missing" if got is _MISSING else repr(got)
                failures.append(f"equals: {arg['path']} is {got_text}, expected {arg['value']!r}")
        elif kind == "nonempty":
            if not get_path(data, arg) or get_path(data, arg) is _MISSING:
                failures.append(f"nonempty: {arg} is empty")
        elif kind == "contains":
            got = get_path(data, arg["path"])
            if not isinstance(got, list) or arg["value"] not in got:
                failures.append(f"contains: {arg['path']} lacks {arg['value']!r}")
        elif kind == "unique":
            keys = [tuple(item.get(k) for k in arg["keys"]) for item in data.get(arg["list"], [])]
            if len(keys) != len(set(keys)):
                failures.append(f"unique: duplicate {arg['keys']} in {arg['list']}")
        elif kind == "max_distance":
            far = [
                item.get("distance_m")
                for item in data.get(arg["list"], [])
                if item.get("distance_m") is None or item["distance_m"] > arg["max_m"]
            ]
            if far:
                limit = arg["max_m"]
                failures.append(f"max_distance: {arg['list']} has {far[:3]} beyond {limit} m")
        elif kind == "sorted_by_distance":
            distances = [item.get("distance_m") for item in data.get(arg, [])]
            if None in distances or distances != sorted(distances):
                failures.append(f"sorted_by_distance: {arg} not nearest first")
        elif kind == "all_have":
            items = data.get(arg["list"], [])
            lacking = sum(get_path(i, arg["field"]) in (None, "", _MISSING) for i in items)
            if lacking:
                what = f"{arg['list']} lack {arg['field']}"
                failures.append(f"all_have: {lacking}/{len(items)} {what}")
        elif kind == "all_null":
            items = data.get(arg["list"], [])
            if any(item.get(arg["field"]) is not None for item in items):
                failures.append(f"all_null: some {arg['list']} have {arg['field']}")
        else:
            failures.append(f"unknown check {kind}")
    return failures


def meaning(
    cases: list[dict[str, Any]], *, offline_only: bool, verbose: bool = True
) -> dict[str, Any]:
    """Run each meaning case on a server with or without the keys it asks for."""
    servers: dict[bool, StdioServer] = {}
    rows = []
    try:
        for case in cases:
            if offline_only and not case.get("offline"):
                continue
            keep = case.get("keys", "env") != "none"
            if keep not in servers:
                servers[keep] = StdioServer(keep_keys=keep)
            started = time.monotonic()
            result = servers[keep].call(case["tool"], case["args"])
            failures = assess(case["expect"], result)
            seconds = round(time.monotonic() - started, 2)
            rows.append(
                {
                    "id": case["id"],
                    "tool": case["tool"],
                    "passed": not failures,
                    "seconds": seconds,
                    "failures": failures,
                }
            )
            if verbose:
                mark = "PASS" if not failures else "FAIL"
                print(f"{case['id']} {case['tool']:28} {mark} {seconds:6.2f}s", flush=True)
                for failure in failures:
                    print(f"    {failure}", flush=True)
    finally:
        for server in servers.values():
            server.close()
    passed = sum(row["passed"] for row in rows)
    return {"passed": passed, "total": len(rows), "cases": rows}


def score(q: dict[str, Any], calls: list[dict[str, Any]]) -> dict[str, Any]:
    """Did the agent call each expected tool (or an allowed alternative) near the expected place?"""
    missing, far = [], []
    for step in q["steps"]:
        accepted = {step["tool"], *step.get("alternatives", [])}
        matching = [c for c in calls if c["tool"] in accepted]
        if not matching:
            missing.append(step["tool"])
            continue
        expected_point = point_of(step["args"])
        if not step.get("point_check", q.get("point_check", True)) or expected_point is None:
            continue
        tolerance = step.get("tolerance_km", DEFAULT_TOLERANCE_KM)
        points = [p for p in (point_of(c["args"]) for c in matching) if p is not None]
        if points and min(distance_km(expected_point, p) for p in points) > tolerance:
            far.append(step["tool"])
    return {"passed": not missing and not far, "missing_tools": missing, "wrong_place": far}


LLM_KEY_ENV = ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY")
OPENROUTER_BASE_URL = "https://openrouter.ai/api"


def _model_client(model: str) -> tuple[Any, str, dict[str, Any]]:
    """The Anthropic SDK client, the model id and provider-only request options.

    Uses the Anthropic API when ANTHROPIC_API_KEY is set (or after `ant auth login`).
    Otherwise, with OPENROUTER_API_KEY, OpenRouter's Anthropic-compatible endpoint: the key
    goes as a Bearer token, `claude-opus-5-5` becomes `anthropic/claude-opus-5.5`, and the
    Anthropic-only server-side fallback is not requested.
    """
    import re

    import anthropic

    if not os.environ.get("ANTHROPIC_API_KEY") and os.environ.get("OPENROUTER_API_KEY"):
        client = anthropic.Anthropic(
            api_key=None,
            auth_token=os.environ["OPENROUTER_API_KEY"],
            base_url=OPENROUTER_BASE_URL,
        )
        if "/" not in model:
            model = "anthropic/" + re.sub(r"-(\d+)-(\d+)$", r"-\1.\2", model)
        return client, model, {}
    extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
    return anthropic.Anthropic(), model, extra


def agent(
    questions: list[dict[str, Any]],
    server: StdioServer,
    *,
    model: str,
    effort: str,
    max_turns: int,
) -> dict[str, Any]:
    import anthropic

    client, model, provider_options = _model_client(model)
    tools = server.tools()
    tool_defs = [
        {
            "name": t["name"],
            "description": t.get("description", ""),
            "input_schema": t["inputSchema"],
        }
        for t in tools.values()
    ]
    rows = []
    for q in questions:
        messages: list[dict[str, Any]] = [{"role": "user", "content": q["question"]}]
        calls: list[dict[str, Any]] = []
        served_by: set[str] = set()
        stop_reason, answer, turns = "", "", 0
        try:
            while turns < max_turns:
                turns += 1
                response = client.beta.messages.create(
                    model=model,
                    max_tokens=16000,
                    system=SYSTEM_PROMPT,
                    tools=tool_defs,
                    messages=messages,
                    output_config={"effort": effort},
                    **provider_options,
                )
                served_by.add(response.model)
                stop_reason = response.stop_reason or ""
                if stop_reason in ("end_turn", "refusal", "max_tokens"):
                    answer = "".join(b.text for b in response.content if b.type == "text")
                    break
                messages.append({"role": "assistant", "content": response.content})
                if stop_reason == "pause_turn":
                    continue
                tool_results = []
                for block in response.content:
                    if block.type != "tool_use":
                        continue
                    args = dict(block.input) if isinstance(block.input, dict) else {}
                    result = server.call(block.name, args)
                    calls.append(
                        {"tool": block.name, "args": args, "is_error": bool(result.get("isError"))}
                    )
                    tool_results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": result_text(result) or "(no text content)",
                            "is_error": bool(result.get("isError")),
                        }
                    )
                messages.append({"role": "user", "content": tool_results})
            else:
                stop_reason = "max_turns"
        except anthropic.RateLimitError as exc:
            stop_reason = f"rate_limited: {exc.message}"
        except anthropic.APIStatusError as exc:
            stop_reason = f"api_error {exc.status_code}: {exc.message}"
        except anthropic.APIConnectionError:
            stop_reason = "connection_error"
        verdict = score(q, calls)
        errored = stop_reason.startswith(("api_error", "rate_limited", "connection_error"))
        rows.append(
            {
                "id": q["id"],
                **verdict,
                "errored": errored,
                "stop_reason": stop_reason,
                "turns": turns,
                "served_by": sorted(served_by),
                "calls": calls,
                "answer": answer,
            }
        )
        mark = "ERROR" if errored else "PASS" if verdict["passed"] else "FAIL"
        tools_called = ",".join(c["tool"] for c in calls) or "-"
        print(f"{q['id']} {mark} {stop_reason:9} {tools_called}", flush=True)
    scored = [r for r in rows if not r["errored"]]
    passed = sum(r["passed"] for r in scored)
    return {
        "model": model,
        "provider": "openrouter"
        if str(client.base_url).startswith(OPENROUTER_BASE_URL)
        else "anthropic",
        "effort": effort,
        "passed": passed,
        "scored": len(scored),
        "api_errors": len(rows) - len(scored),
        "pass_rate": round(passed / len(scored), 3) if scored else 0.0,
        "tool_errors": sum(c["is_error"] for r in rows for c in r["calls"]),
        "questions": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("mode", choices=["check", "live", "agent", "meaning"])
    parser.add_argument("--only", help="Comma-separated question ids, e.g. q01,q09")
    parser.add_argument("--model", default="claude-opus-5-5")
    parser.add_argument(
        "--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"]
    )
    parser.add_argument("--max-turns", type=int, default=8)
    parser.add_argument(
        "--offline", action="store_true", help="meaning: only the cases that need no network"
    )
    parser.add_argument("--no-save", action="store_true", help="Print the summary only")
    args = parser.parse_args(argv)

    wanted = set(args.only.split(",")) if args.only else None
    if args.mode == "meaning":
        cases = [c for c in load_meaning_cases() if wanted is None or c["id"] in wanted]
        report = meaning(cases, offline_only=args.offline)
        return finish(report, args, failed=report["passed"] < report["total"])

    questions = load_questions()
    if wanted is not None:
        questions = [q for q in questions if q["id"] in wanted]

    server = StdioServer(keep_keys=args.mode != "check")
    try:
        if args.mode == "check":
            report = check(questions, server)
        elif args.mode == "live":
            report = live(questions, server)
        else:
            report = agent(
                questions, server, model=args.model, effort=args.effort, max_turns=args.max_turns
            )
    finally:
        server.close()

    return finish(report, args, failed=args.mode == "check" and bool(report["problems"]))


def finish(report: dict[str, Any], args: argparse.Namespace, *, failed: bool) -> int:
    """Print the summary, save results for live runs, and return the exit code."""
    report = {"server_version": server_version(), "mode": args.mode, **report}
    summary = {k: v for k, v in report.items() if k not in ("steps", "questions", "cases")}
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    if not args.no_save and args.mode != "check" and not getattr(args, "offline", False):
        RESULTS_DIR.mkdir(exist_ok=True)
        out = RESULTS_DIR / f"{report['server_version']}-{args.mode}.json"
        out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {out.relative_to(EVALS_DIR.parent)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
