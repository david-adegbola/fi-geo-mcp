"""Replay the worked examples against a live fi-geo-mcp server and record the answers.

    docker compose run -T --rm --no-deps fi-geo-mcp python examples/replay.py

Starts the server over stdio WITHOUT an NLS key (every example works key-free), runs each
scenario's tool calls, and writes examples/recordings/<id>.json (calls and answers) and
<id>.svg (map drawn by render_map_fi). Then run `make docs` to rebuild site/examples.html.
Answers change as the providers update their data; re-running is how you refresh them.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

OUT_DIR = Path(__file__).resolve().parent / "recordings"

SENATE_SQUARE = {"x": 24.9526, "y": 60.1694}
KOLI = {"x": 29.98, "y": 63.10}
KOLI_STAND = {"x": 29.9663, "y": 63.0969}  # inside a forest stand west of KOLI


class StdioServer:
    """Minimal MCP client: newline-delimited JSON-RPC over the server's stdin/stdout."""

    def __init__(self) -> None:
        env = {k: v for k, v in os.environ.items() if k != "NLS_API_KEY"}
        self._proc = subprocess.Popen(
            [sys.executable, "-m", "fi_geo_mcp.server", "--transport", "stdio"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            env=env,
            # Settings also reads .env files from the working directory: start elsewhere,
            # so a local .env.local key never leaks into the key-free recordings.
            cwd=tempfile.gettempdir(),
        )
        self._next_id = 0
        self._request(
            "initialize",
            {
                "protocolVersion": "2025-06-18",
                "capabilities": {},
                "clientInfo": {"name": "fi-geo-mcp-replay", "version": "1"},
            },
        )
        self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})

    def _send(self, message: dict[str, Any]) -> None:
        assert self._proc.stdin is not None
        self._proc.stdin.write(json.dumps(message) + "\n")
        self._proc.stdin.flush()

    def _request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self._next_id += 1
        self._send({"jsonrpc": "2.0", "id": self._next_id, "method": method, "params": params})
        assert self._proc.stdout is not None
        while True:
            message = json.loads(self._proc.stdout.readline())
            if message.get("id") == self._next_id:
                if "error" in message:
                    raise RuntimeError(message["error"])
                return message["result"]

    def call(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        result = self._request("tools/call", {"name": name, "arguments": arguments})
        if result.get("isError"):
            raise RuntimeError(f"{name} failed: {result['content'][0]['text']}")
        return result["structuredContent"]

    def close(self) -> None:
        self._proc.terminate()
        self._proc.wait(timeout=10)


def _point(centroid: dict[str, Any], **props: Any) -> dict[str, Any]:
    wgs = centroid["wgs84"]
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [wgs["lon"], wgs["lat"]]},
        "properties": props,
    }


def _circle(center: dict[str, float], radius_m: float, name: str) -> dict[str, Any]:
    """The searched area (an `around` circle) as a 64-sided WGS84 polygon, for the map."""
    import math

    from fi_geo_mcp.crs import get_transformer

    cx, cy = get_transformer("EPSG:4326", "EPSG:3067").transform(center["x"], center["y"])
    to_wgs = get_transformer("EPSG:3067", "EPSG:4326")
    corners = [
        to_wgs.transform(
            cx + radius_m * math.cos(2 * math.pi * i / 64),
            cy + radius_m * math.sin(2 * math.pi * i / 64),
        )
        for i in range(65)
    ]
    return {
        "type": "Feature",
        "geometry": {
            "type": "Polygon",
            "coordinates": [[[round(x, 6), round(y, 6)] for x, y in corners]],
        },
        "properties": {"name": name},
    }


def _plot_screening_map(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    constraints = steps[0]["result"]
    features = [_circle(SENATE_SQUARE, 300, "Search area (300 m)")]
    for site in constraints.get("heritage_sites", [])[:12]:
        # A buffer zone's centroid can be kilometres from the search area (Suomenlinna).
        if site.get("centroid") and not site.get("buffer_zone"):
            features.append(_point(site["centroid"], name=site["name"]))
    return features


def _forest_map(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    stands = steps[0]["result"]
    features = [_circle(KOLI, 500, "Search area (500 m)")]
    for stand in stands.get("stands", []):
        volume = stand.get("volume_m3_per_ha")
        label = f"{volume:.0f} m³/ha" if volume is not None else "no volume"
        if stand.get("centroid"):
            features.append(_point(stand["centroid"], name=label))
    return features


SCENARIOS: list[dict[str, Any]] = [
    {
        "id": "plot-screening-senaatintori",
        "title": "Desk screening of a plot in central Helsinki",
        "question": (
            "I'm looking at a plot at Senaatintori in Helsinki. Within 300 m, are there "
            "heritage sites, protected areas, flood zones or groundwater areas, and what is "
            "the ground like?"
        ),
        "calls": [
            (
                "get_site_constraints_fi",
                {"around": {**SENATE_SQUARE, "radius_m": 300}, "limit": 10},
            ),
            ("query_soil_fi", {"around": {**SENATE_SQUARE, "radius_m": 300}}),
        ],
        "map": (_plot_screening_map, "Heritage sites within 300 m of Senaatintori"),
    },
    {
        "id": "forest-check-koli",
        "title": "Forest check near Koli",
        "question": (
            "What do the open forest data say about the forest within 500 m of this point "
            "near Koli (63.10 N, 29.98 E)? Any key habitats or planned harvests?"
        ),
        "calls": [
            ("query_forest_stands_fi", {"around": {**KOLI, "radius_m": 500}, "limit": 25}),
            ("get_forest_inventory_fi", KOLI_STAND),
            ("query_key_habitats_fi", {"around": {**KOLI, "radius_m": 1000}}),
            ("query_harvest_notices_fi", {"around": {**KOLI, "radius_m": 1000}}),
        ],
        "map": (_forest_map, "Forest stands within 500 m (label: volume m³/ha)"),
    },
    {
        "id": "flood-soil-senaatintori",
        "title": "Flood and groundwater check in central Helsinki",
        "question": (
            "Is Senaatintori in Helsinki inside a mapped flood zone or a groundwater area, "
            "and what were the recent weather and snow conditions nearby?"
        ),
        "calls": [
            ("query_groundwater_flood_fi", {"around": {**SENATE_SQUARE, "radius_m": 300}}),
            ("get_ground_conditions_fi", {**SENATE_SQUARE, "days": 7}),
        ],
        "map": None,
    },
]


def run_scenario(server: StdioServer, scenario: dict[str, Any]) -> None:
    steps = []
    for name, arguments in scenario["calls"]:
        print(f"  {name}", file=sys.stderr)
        steps.append({"tool": name, "arguments": arguments, "result": server.call(name, arguments)})
    record = {k: scenario[k] for k in ("id", "title", "question")} | {"steps": steps}
    if scenario["map"]:
        build: Callable[[list[dict[str, Any]]], list[dict[str, Any]]] = scenario["map"][0]
        map_args = {
            "features": build(steps),
            "title": scenario["map"][1],
            "label_property": "name",
            "width": 720,
        }
        rendered = server.call("render_map_fi", map_args)
        (OUT_DIR / f"{scenario['id']}.svg").write_text(rendered["svg"], encoding="utf-8")
        record["map"] = {"tool": "render_map_fi", "feature_count": rendered["feature_count"]}
    (OUT_DIR / f"{scenario['id']}.json").write_text(
        json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def main() -> None:
    OUT_DIR.mkdir(exist_ok=True)
    wanted = set(sys.argv[1:])
    server = StdioServer()
    try:
        for scenario in SCENARIOS:
            if wanted and scenario["id"] not in wanted:
                continue
            print(scenario["id"], file=sys.stderr)
            run_scenario(server, scenario)
    finally:
        server.close()


if __name__ == "__main__":
    main()
