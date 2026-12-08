"""Which tools are ready with the credentials at hand, and how to enable the rest.

Used by `fi-geo-mcp --check` (stdio setup, read from the environment) and by
`get_data_sources_fi` (per connection, so HTTP header keys count). Never reports a key's
value, only whether it is set.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fi_geo_mcp.resources import get_sources_data
from fi_geo_mcp.toolsets import TOOLSETS

START_URL = "https://david-adegbola.github.io/fi-geo-mcp/start.html"


@dataclass(frozen=True)
class Credential:
    name: str
    env_vars: tuple[str, ...]
    http_headers: tuple[str, ...]
    how_to_get: str


CREDENTIALS: dict[str, Credential] = {
    "nls": Credential(
        name="NLS API key",
        env_vars=("NLS_API_KEY",),
        http_headers=("X-NLS-API-Key",),
        how_to_get=(
            "Free personal key from the National Land Survey "
            f"(https://omatili.maanmittauslaitos.fi/). Setup: {START_URL}#step-key"
        ),
    ),
    "copernicus": Credential(
        name="Copernicus Data Space OAuth client",
        env_vars=("COPERNICUS_CLIENT_ID", "COPERNICUS_CLIENT_SECRET"),
        http_headers=("X-Copernicus-Client-Id", "X-Copernicus-Client-Secret"),
        how_to_get=(
            "Free account at https://dataspace.copernicus.eu/, then create an OAuth client "
            "in the dashboard's user settings."
        ),
    ),
}


def tool_credentials() -> dict[str, str]:
    """Tool name -> credential id, for every tool whose source needs a key."""
    needs: dict[str, str] = {}
    for source in get_sources_data()["sources"]:
        if not source.get("requires_api_key"):
            continue
        credential = "copernicus" if source["id"].startswith("copernicus") else "nls"
        for tool in source["tools"]:
            needs[tool] = credential
    return needs


def setup_report(
    *, available: dict[str, bool], enabled_tools: frozenset[str] | None = None
) -> dict[str, Any]:
    """Readiness of every tool given which credentials are `available` (id -> bool).

    `enabled_tools` is the set the toolset selection loads (None = all). Tools that are not
    loaded are listed separately so the report explains why they are missing.
    """
    needs = tool_credentials()
    all_tools = [tool for names in TOOLSETS.values() for tool in names]
    ready: list[str] = []
    missing: dict[str, list[str]] = {}
    not_loaded: list[str] = []
    for tool in all_tools:
        if enabled_tools is not None and tool not in enabled_tools:
            not_loaded.append(tool)
            continue
        credential = needs.get(tool)
        if credential is None or available.get(credential, False):
            ready.append(tool)
        else:
            missing.setdefault(credential, []).append(tool)
    return {
        "tools_ready": ready,
        "tools_needing_credentials": [
            {
                "credential": CREDENTIALS[cid].name,
                "tools": tools,
                "env_vars": list(CREDENTIALS[cid].env_vars),
                "http_headers": list(CREDENTIALS[cid].http_headers),
                "how_to_get": CREDENTIALS[cid].how_to_get,
            }
            for cid, tools in missing.items()
        ],
        "tools_not_loaded": not_loaded,
        "credentials": {CREDENTIALS[cid].name: bool(available.get(cid)) for cid in CREDENTIALS},
    }


def format_report(report: dict[str, Any]) -> str:
    """Plain-text rendering for the terminal."""
    lines = ["fi-geo-mcp setup check", ""]
    for name, present in report["credentials"].items():
        lines.append(f"  {name}: {'set' if present else 'not set'}")
    lines += ["", f"Ready ({_tools(len(report['tools_ready']))}):"]
    lines += [f"  {tool}" for tool in report["tools_ready"]]
    for group in report["tools_needing_credentials"]:
        lines += [
            "",
            f"Need {group['credential']} ({_tools(len(group['tools']))}):",
            *[f"  {tool}" for tool in group["tools"]],
            f"  Set {' and '.join(group['env_vars'])} in the environment (stdio), or send "
            f"{' and '.join(group['http_headers'])} with each request (HTTP).",
            f"  {group['how_to_get']}",
        ]
    if report["tools_not_loaded"]:
        lines += [
            "",
            f"Not loaded by FI_GEO_TOOLSETS ({_tools(len(report['tools_not_loaded']))}):",
            "  " + ", ".join(report["tools_not_loaded"]),
        ]
    return "\n".join(lines) + "\n"


def _tools(n: int) -> str:
    return f"{n} tool" if n == 1 else f"{n} tools"
