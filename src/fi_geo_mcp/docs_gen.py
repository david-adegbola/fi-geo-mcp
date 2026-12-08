"""Generate the site's tool reference and dataset reference from the live server and catalogue.

    docker compose run --rm --no-deps fi-geo-mcp python -m fi_geo_mcp.docs_gen site

Output is deterministic (no timestamps), so tests can require the committed pages to match.
"""

from __future__ import annotations

import asyncio
import json
import re
import sys
from html import escape
from pathlib import Path
from typing import Any

from fi_geo_mcp.catalogue import NOT_STATED
from fi_geo_mcp.config import Settings
from fi_geo_mcp.resources import get_sources_data
from fi_geo_mcp.toolsets import TOOLSET_DESCRIPTIONS, TOOLSETS

SITE_URL = "https://david-adegbola.github.io/fi-geo-mcp"

SENATE_SQUARE = {"x": 24.9526, "y": 60.1694}
KOLI = {"x": 29.98, "y": 63.10}
_SMALL_POLYGON = {
    "type": "Polygon",
    "coordinates": [
        [[29.97, 63.095], [29.99, 63.095], [29.99, 63.105], [29.97, 63.105], [29.97, 63.095]]
    ],
}

# One realistic call per tool; tests validate each against the tool's input model.
EXAMPLE_CALLS: dict[str, dict[str, Any]] = {
    "geocode_place_fi": {"query": "Senaatintori, Helsinki", "limit": 3},
    "reverse_geocode_fi": {**SENATE_SQUARE, "limit": 3},
    "query_geographic_names_fi": {"name": "Koli", "limit": 5},
    "transform_coordinates": {
        "source_crs": "EPSG:4326",
        "target_crs": "EPSG:3067",
        "point": SENATE_SQUARE,
    },
    "get_crs_reference_fi": {},
    "get_data_sources_fi": {},
    "search_datasets_fi": {"query": "pohjavesi", "limit": 5},
    "query_forest_stands_fi": {"around": {**KOLI, "radius_m": 500}, "limit": 10},
    "query_harvest_notices_fi": {"around": {**KOLI, "radius_m": 1000}},
    "query_key_habitats_fi": {"around": {**KOLI, "radius_m": 1000}},
    "get_forest_inventory_fi": KOLI,
    "get_vegetation_index_fi": {
        "area": _SMALL_POLYGON,
        "start_date": "2026-06-01",
        "end_date": "2026-08-31",
    },
    "get_site_constraints_fi": {"around": {**SENATE_SQUARE, "radius_m": 300}},
    "query_protected_areas_fi": {"around": {**KOLI, "radius_m": 2000}},
    "query_heritage_sites_fi": {"around": {**SENATE_SQUARE, "radius_m": 300}},
    "query_soil_fi": {"around": {**KOLI, "radius_m": 500}},
    "query_groundwater_flood_fi": {"around": {**SENATE_SQUARE, "radius_m": 300}},
    "get_ground_conditions_fi": {**KOLI, "days": 7},
    "lookup_property_fi": {"property_id": "49-452-2-1321"},
    "get_terrain_fi": KOLI,
    "run_geo_operation_fi": {"operation": "area", "geometry": _SMALL_POLYGON},
    "render_map_fi": {
        "features": [
            {"type": "Feature", "geometry": _SMALL_POLYGON, "properties": {"name": "Area"}}
        ],
        "title": "Study area",
    },
    "export_fi": {
        "features": [
            {"type": "Feature", "geometry": _SMALL_POLYGON, "properties": {"name": "Area"}}
        ],
        "format": "geojson",
    },
}

# Offline tools whose answers are short and deterministic: shown on the page.
EXAMPLE_ANSWER_TOOLS = ("transform_coordinates", "run_geo_operation_fi")

_NAV = (
    ("start.html", "Start"),
    ("./#ask", "Examples"),
    ("tools.html", "Tools"),
    ("datasets.html", "Datasets"),
    ("./#glossary", "Glossary"),
)


def _page(*, filename: str, title: str, description: str, body: str) -> str:
    nav = "\n".join(
        f'          <li><a href="./{href.removeprefix("./")}"'
        f"{' aria-current="page"' if href == filename else ''}>{label}</a></li>"
        for href, label in _NAV
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{escape(title)} · fi-geo-mcp</title>
  <meta name="description" content="{escape(description)}">
  <meta name="theme-color" content="#0B1F33">
  <link rel="canonical" href="{SITE_URL}/{filename}">
  <link rel="icon" type="image/svg+xml" href="./assets/favicon.svg">
  <link rel="icon" type="image/png" sizes="32x32" href="./assets/favicon-32x32.png">
  <link rel="apple-touch-icon" sizes="180x180" href="./assets/apple-touch-icon.png">
  <link rel="manifest" href="./site.webmanifest">
  <meta property="og:type" content="article">
  <meta property="og:site_name" content="fi-geo-mcp">
  <meta property="og:title" content="{escape(title)} · fi-geo-mcp">
  <meta property="og:description" content="{escape(description)}">
  <meta property="og:url" content="{SITE_URL}/{filename}">
  <meta property="og:image" content="{SITE_URL}/assets/og-image.png">
  <meta name="twitter:card" content="summary_large_image">
  <link rel="stylesheet" href="./styles.css">
</head>
<body>
  <a class="skip-link" href="#main">Skip to content</a>

  <header class="site-header">
    <div class="container header-inner">
      <a class="brand" href="./">
        <span class="brand-mark" aria-hidden="true"></span>
        <span>fi-geo-mcp</span>
      </a>
      <nav aria-label="Primary">
        <ul class="nav-list">
{nav}
          <li><a href="https://github.com/david-adegbola/fi-geo-mcp" rel="noopener">GitHub</a></li>
        </ul>
      </nav>
    </div>
  </header>

  <main id="main" tabindex="-1">
{body}
  </main>

  <footer class="site-footer">
    <div class="container footer-inner">
{_ATTRIBUTION}
      <p class="muted">
        Generated from the server's live schemas by <code>python -m fi_geo_mcp.docs_gen</code>.
        Open-source software under the MIT License.
      </p>
    </div>
  </footer>
</body>
</html>
"""


_ATTRIBUTION = (
    "      <p>\n        <strong>Data attribution:</strong> Contains open data from the National "
    "Land Survey of Finland, the Finnish Forest Centre, Natural Resources Institute Finland "
    "(Luke), the Finnish Environment Institute (SYKE), the Finnish Heritage Agency, the "
    "Geological Survey of Finland (GTK) and the Finnish Meteorological Institute, licensed "
    'under <a href="https://creativecommons.org/licenses/by/4.0/" rel="noopener">CC BY 4.0</a>, '
    "and modified Copernicus Sentinel data.\n      </p>"
)


# --- JSON Schema rendering -------------------------------------------------------------


def _resolve(schema: dict[str, Any], defs: dict[str, Any]) -> dict[str, Any]:
    ref = schema.get("$ref")
    if ref:
        return defs.get(ref.rsplit("/", 1)[-1], {})
    return schema


def _type_label(schema: dict[str, Any], defs: dict[str, Any]) -> str:
    if "$ref" in schema:
        return schema["$ref"].rsplit("/", 1)[-1]
    if "const" in schema:
        return json.dumps(schema["const"])
    if "enum" in schema:
        return " | ".join(json.dumps(v, ensure_ascii=False) for v in schema["enum"])
    for key in ("anyOf", "oneOf"):
        if key in schema:
            parts = [_type_label(s, defs) for s in schema[key] if s.get("type") != "null"]
            return " | ".join(dict.fromkeys(parts)) or "null"
    kind = schema.get("type")
    if kind == "array":
        return f"array of {_type_label(schema.get('items', {}), defs)}"
    if isinstance(kind, list):
        return " | ".join(k for k in kind if k != "null")
    return kind or "object"


_CONSTRAINTS = (
    ("minimum", "≥ {}"),
    ("exclusiveMinimum", "> {}"),
    ("maximum", "≤ {}"),
    ("exclusiveMaximum", "< {}"),
    ("minLength", "min length {}"),
    ("maxLength", "max length {}"),
    ("minItems", "min {} items"),
    ("maxItems", "max {} items"),
)


def _constraints(schema: dict[str, Any]) -> str:
    branches = [schema, *schema.get("anyOf", [])]
    found = [
        template.format(branch[key])
        for branch in branches
        for key, template in _CONSTRAINTS
        if key in branch
    ]
    return ", ".join(dict.fromkeys(found))


def _description(schema: dict[str, Any], defs: dict[str, Any]) -> str:
    if schema.get("description"):
        return str(schema["description"])
    return str(_resolve(schema, defs).get("description", ""))


def _params_table(schema: dict[str, Any]) -> str:
    props = schema.get("properties", {})
    if not props:
        return '<p class="muted">No parameters.</p>'
    defs = schema.get("$defs", {})
    required = set(schema.get("required", []))
    rows = []
    for name, prop in props.items():
        default = (
            "required"
            if name in required
            else (json.dumps(prop["default"], ensure_ascii=False) if "default" in prop else "—")
        )
        rows.append(
            "          <tr>"
            f"<td><code>{escape(name)}</code></td>"
            f"<td>{escape(_type_label(prop, defs))}</td>"
            f"<td>{escape(default)}</td>"
            f"<td>{escape(_constraints(prop))}</td>"
            f"<td>{escape(_description(prop, defs))}</td>"
            "</tr>"
        )
    return (
        '        <div class="table-wrap"><table class="ref-table">\n'
        "          <thead><tr><th>Parameter</th><th>Type</th><th>Default</th>"
        "<th>Limits</th><th>Description</th></tr></thead>\n"
        "          <tbody>\n" + "\n".join(rows) + "\n          </tbody>\n"
        "        </table></div>"
    )


def _output_table(schema: dict[str, Any] | None) -> str:
    props = (schema or {}).get("properties", {})
    if not props:
        return '<p class="muted">Free-form JSON object.</p>'
    defs = (schema or {}).get("$defs", {})
    rows = [
        "          <tr>"
        f"<td><code>{escape(name)}</code></td>"
        f"<td>{escape(_type_label(prop, defs))}</td>"
        f"<td>{escape(_description(prop, defs))}</td>"
        "</tr>"
        for name, prop in props.items()
    ]
    return (
        '        <div class="table-wrap"><table class="ref-table">\n'
        "          <thead><tr><th>Field</th><th>Type</th><th>Description</th></tr></thead>\n"
        "          <tbody>\n" + "\n".join(rows) + "\n          </tbody>\n"
        "        </table></div>"
    )


def _code(value: Any, label: str) -> str:
    text = json.dumps(value, indent=2, ensure_ascii=False)
    return (
        f'        <p class="code-label">{escape(label)}</p>\n'
        f'        <pre class="ref-code"><code>{escape(text)}</code></pre>'
    )


# --- Pages -------------------------------------------------------------------------------


def _tool_sources(sources: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    by_tool: dict[str, list[dict[str, Any]]] = {}
    for source in sources:
        for tool in source["tools"]:
            by_tool.setdefault(tool, []).append(source)
    return by_tool


async def _collect_tools() -> tuple[dict[str, Any], dict[str, Any]]:
    from fi_geo_mcp.server import create_server

    server = create_server(Settings(_env_file=None, nls_api_key=None))
    tools = {tool.name: tool for tool in await server.list_tools()}
    answers = {}
    for name in EXAMPLE_ANSWER_TOOLS:
        result = await server.call_tool(name, EXAMPLE_CALLS[name])
        answers[name] = result.structured_content
    return tools, answers


def render_tools_page(tools: dict[str, Any], answers: dict[str, Any]) -> str:
    sources = _tool_sources(get_sources_data()["sources"])
    toc = []
    sections = []
    for toolset, names in TOOLSETS.items():
        toc.append(
            f'          <li><a href="#set-{toolset}">{toolset}</a> — '
            f"{escape(TOOLSET_DESCRIPTIONS[toolset])}</li>"
        )
        sections.append(
            f'    <section class="section section-sheet" aria-labelledby="set-{toolset}">\n'
            f'      <div class="container">\n'
            f'        <p class="eyebrow">Toolset</p>\n'
            f'        <h2 id="set-{toolset}">{toolset}</h2>\n'
            f'        <p class="section-intro">{escape(TOOLSET_DESCRIPTIONS[toolset])}</p>\n'
            "      </div>\n    </section>"
        )
        for name in names:
            tool = tools[name]
            used = sources.get(name, [])
            needs_key = any(s.get("requires_api_key") for s in used)
            badges = [
                "offline" if not used else "live data",
                "key needed" if needs_key else "no key",
            ]
            source_links = (
                ", ".join(
                    f'<a href="./datasets.html#{s["id"]}">{escape(s["name"])}</a>' for s in used
                )
                or "None (runs offline)."
            )
            parts = [
                f'    <section class="section ref-tool" aria-labelledby="{name}">',
                '      <div class="container">',
                f'        <h3 id="{name}"><code>{name}</code></h3>',
                f'        <p class="ref-title">{escape(tool.title or "")}</p>',
                '        <p class="ref-badges">'
                + " ".join(f'<span class="badge">{b}</span>' for b in badges)
                + "</p>",
                f"        <p>{escape(tool.description or '')}</p>",
                f"        <p><strong>Data:</strong> {source_links}</p>",
                "        <h4>Parameters</h4>",
                _params_table(tool.input_schema),
                "        <h4>Returns</h4>",
                _output_table(tool.output_schema),
                "        <h4>Example</h4>",
                _code({"name": name, "arguments": EXAMPLE_CALLS[name]}, "Call"),
            ]
            if name in answers:
                parts.append(_code(answers[name], "Answer"))
            parts += ["      </div>", "    </section>"]
            sections.append("\n".join(parts))

    body = f"""    <section class="section" aria-labelledby="ref-title">
      <div class="container">
        <p class="eyebrow">Reference · {len(tools)} tools</p>
        <h1 id="ref-title">Tool reference</h1>
        <p class="section-intro">
          Every tool's parameters, limits and returned fields, generated from the schemas the
          server publishes. All tools are read-only. Networked tools also accept
          <code>response_format</code> and return <code>provenance</code>; see
          <a href="./datasets.html">Datasets</a> for where each answer comes from.
        </p>
        <ul class="next-list">
{chr(10).join(toc)}
        </ul>
      </div>
    </section>
{chr(10).join(sections)}"""
    return _page(
        filename="tools.html",
        title="Tool reference",
        description=(
            "Parameters, limits, returned fields and example calls for every fi-geo-mcp tool, "
            "generated from the live MCP schemas."
        ),
        body=body,
    )


def _inline(text: str) -> str:
    """Escape text and render `backticks` as <code>."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", escape(text))


def _field(label: str, value: str | None) -> str:
    if not value:
        return ""
    css = ' class="muted"' if value == NOT_STATED else ""
    return f"          <dt>{escape(label)}</dt><dd{css}>{_inline(value)}</dd>"


def render_datasets_page() -> str:
    sources = get_sources_data()["sources"]
    toc = "\n".join(
        f'          <li><a href="#{s["id"]}">{escape(s["name"])}</a> — {escape(s["provider"])}</li>'
        for s in sources
    )
    sections = []
    for s in sources:
        ref = s["reference"]
        tools = ", ".join(f'<a href="./tools.html#{t}"><code>{t}</code></a>' for t in s["tools"])
        limitations = "".join(f"<li>{_inline(item)}</li>" for item in ref["limitations"])
        docs = " · ".join(
            f'<a href="{escape(url)}" rel="noopener">{escape(url.split("/")[2])}</a>'
            for url in ref["docs"]
        )
        key = "Yes — your own key (" + escape(s.get("env_var", "client credentials")) + ")"
        fields = "\n".join(
            f
            for f in (
                _field("Contents", ref["contents"]),
                _field("Update cadence", ref["update_cadence"]),
                _field("Vintage", ref["vintage"]),
                _field("Resolution / scale", ref["resolution"]),
                _field("Coordinate system", ref["crs"]),
                _field("Height system", ref.get("height_system")),
                _field("Accuracy", ref["accuracy"]),
                _field("Licence", s["license"]),
            )
            if f
        )
        sections.append(
            f"""    <section class="section ref-dataset" aria-labelledby="{s["id"]}">
      <div class="container">
        <p class="eyebrow">{escape(s["provider"])}</p>
        <h2 id="{s["id"]}">{escape(s["name"])}</h2>
        <dl class="ref-facts">
{fields}
          <dt>Key needed</dt><dd>{key if s["requires_api_key"] else "No"}</dd>
          <dt>Used by</dt><dd>{tools}</dd>
          <dt>Endpoint</dt><dd><code>{escape(s["base_url"])}</code></dd>
          <dt>Provider docs</dt><dd>{docs}</dd>
        </dl>
        {f"<h3>Known limits</h3><ul>{limitations}</ul>" if limitations else ""}
        <h3>How to cite</h3>
        <p class="cite">{escape(ref["how_to_cite"])}</p>
        <p class="muted">Attribution shown in answers: {escape(s["attribution"])}</p>
      </div>
    </section>"""
        )
    body = f"""    <section class="section" aria-labelledby="ds-title">
      <div class="container">
        <p class="eyebrow">Reference · {len(sources)} datasets</p>
        <h1 id="ds-title">Dataset reference</h1>
        <p class="section-intro">
          Where each answer comes from: provider, freshness, resolution, coordinate system,
          accuracy, known gaps and how to cite it. Facts come from the providers' own pages,
          linked under each dataset; where a provider does not say, this page says so.
          Replace <code>{{date}}</code> in a citation with the month and year from the answer's
          <code>provenance.retrieved_at</code>.
        </p>
        <ul class="next-list">
{toc}
        </ul>
      </div>
    </section>
{chr(10).join(sections)}"""
    return _page(
        filename="datasets.html",
        title="Dataset reference",
        description=(
            "Provider, update cadence, resolution, coordinate system, accuracy, known gaps and "
            "citation text for every dataset fi-geo-mcp queries."
        ),
        body=body,
    )


def render_all() -> dict[str, str]:
    tools, answers = asyncio.run(_collect_tools())
    return {
        "tools.html": render_tools_page(tools, answers),
        "datasets.html": render_datasets_page(),
    }


def main(argv: list[str] | None = None) -> None:
    out_dir = Path((argv or sys.argv[1:] or ["site"])[0])
    for filename, content in render_all().items():
        (out_dir / filename).write_text(content, encoding="utf-8")
        print(f"wrote {out_dir / filename}", file=sys.stderr)


if __name__ == "__main__":
    main()
