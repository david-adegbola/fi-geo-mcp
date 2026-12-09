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
from fi_geo_mcp.docs_l10n import LANGS, SCENARIOS, TEMPLATES, TERMS, UI, render_home_body
from fi_geo_mcp.resources import get_sources_data
from fi_geo_mcp.toolsets import TOOLSET_DESCRIPTIONS, TOOLSETS

SITE_URL = "https://david-adegbola.github.io/fi-geo-mcp"
RECORDINGS_DIR = Path(__file__).resolve().parents[2] / "examples" / "recordings"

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
    ("examples.html", "Examples"),
    ("tools.html", "Tools"),
    ("datasets.html", "Datasets"),
    ("guides.html", "Guides"),
    ("limits.html", "Limits & privacy"),
    ("./#glossary", "Glossary"),
)


# Pages that exist in Finnish and Swedish too (site/fi/, site/sv/).
TRANSLATED_PAGES = ("index.html", "examples.html")


def _alternates(page: str) -> str:
    """hreflang links for a page that has Finnish and Swedish versions."""
    path = "" if page == "index.html" else page
    links = [("en", f"{SITE_URL}/{path}")]
    links += [(lang, f"{SITE_URL}/{lang}/{path}") for lang in LANGS]
    links.append(("x-default", f"{SITE_URL}/{path}"))
    return "".join(
        f'\n  <link rel="alternate" hreflang="{code}" href="{href}">' for code, href in links
    )


def _page(*, filename: str, title: str, description: str, body: str, lang: str = "en") -> str:
    """Wrap a page body in the site chrome. `filename` is relative to site/ (e.g. fi/x.html)."""
    page = filename.rsplit("/", 1)[-1]
    root = "./" if lang == "en" else "../"
    if lang == "en":
        nav_items = [
            (f"./{href.removeprefix('./')}", label, href == filename) for href, label in _NAV
        ]
        nav_label, skip = "Primary", "Skip to content"
        footer = (
            f'{_ATTRIBUTION}\n      <p class="muted">\n        Generated from the server\'s live '
            "schemas by <code>python -m fi_geo_mcp.docs_gen</code>.\n        Open-source "
            "software under the MIT License.\n      </p>"
        )
        if page in TRANSLATED_PAGES:
            switch = " · ".join(
                f'<a href="./{code}/{"" if page == "index.html" else page}" lang="{code}" '
                f'hreflang="{code}">{UI[code]["language_name"]}</a>'
                for code in LANGS
            )
            footer += f'\n      <p class="muted">{switch}</p>'
    else:
        ui = UI[lang]
        nav_items = [
            (href, label, href == f"./{page}" or (href == "./" and page == "index.html"))
            for href, label in ui["nav"]
        ]
        nav_label, skip = ui["nav_label"], ui["skip"]
        footer = (
            f"      <p>\n        {ui['attribution']}\n      </p>\n"
            f'      <p class="muted">\n        {ui["footer"]}\n      </p>'
        )
    nav = "\n".join(
        f'          <li><a href="{href}"{' aria-current="page"' if current else ""}'
        f"{' lang="en"' if lang != 'en' and href.startswith('../') else ''}>{label}</a></li>"
        for href, label, current in nav_items
    )
    canonical = filename.removesuffix("index.html")
    alternates = _alternates(page) if page in TRANSLATED_PAGES else ""
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{escape(title)} · fi-geo-mcp</title>
  <meta name="description" content="{escape(description)}">
  <meta name="theme-color" content="#0B1F33">
  <link rel="canonical" href="{SITE_URL}/{canonical}">{alternates}
  <link rel="icon" type="image/svg+xml" href="{root}assets/favicon.svg">
  <link rel="icon" type="image/png" sizes="32x32" href="{root}assets/favicon-32x32.png">
  <link rel="apple-touch-icon" sizes="180x180" href="{root}assets/apple-touch-icon.png">
  <link rel="manifest" href="{root}site.webmanifest">
  <meta property="og:type" content="article">
  <meta property="og:site_name" content="fi-geo-mcp">
  <meta property="og:title" content="{escape(title)} · fi-geo-mcp">
  <meta property="og:description" content="{escape(description)}">
  <meta property="og:url" content="{SITE_URL}/{canonical}">
  <meta property="og:image" content="{SITE_URL}/assets/og-image.png">
  <meta name="twitter:card" content="summary_large_image">
  <link rel="stylesheet" href="{root}styles.css">
</head>
<body>
  <a class="skip-link" href="#main">{skip}</a>

  <header class="site-header">
    <div class="container header-inner">
      <a class="brand" href="./">
        <span class="brand-mark" aria-hidden="true"></span>
        <span>fi-geo-mcp</span>
      </a>
      <nav aria-label="{nav_label}">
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
{footer}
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
    from mcp.types import CallToolResult

    from fi_geo_mcp.server import create_server

    # _env_file is a pydantic-settings init argument that mypy cannot see.
    server = create_server(Settings(_env_file=None, nls_api_key=None))  # type: ignore[call-arg]
    tools = {tool.name: tool for tool in await server.list_tools()}
    answers = {}
    for name in EXAMPLE_ANSWER_TOOLS:
        result = await server.call_tool(name, EXAMPLE_CALLS[name])
        assert isinstance(result, CallToolResult), name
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


def _rows(rows: list[tuple[str, str]]) -> str:
    return "\n".join(
        f"            <tr><td>{escape(a)}</td><td>{_inline(b)}</td></tr>" for a, b in rows
    )


def render_limits_page() -> str:
    from fi_geo_mcp.clients.base import MAX_UPSTREAM_RESPONSE_BYTES
    from fi_geo_mcp.config import Settings as _Settings
    from fi_geo_mcp.schemas.geoprocessing import MAX_BUFFER_M, MAX_INPUT_VERTICES
    from fi_geo_mcp.schemas.output import (
        MAX_OUTPUT_CHARS,
        MAX_OUTPUT_FEATURES,
        MAX_OUTPUT_VERTICES,
    )
    from fi_geo_mcp.schemas.property import MAX_PARCELS
    from fi_geo_mcp.schemas.terrain import MAX_TERRAIN_SIDE_M
    from fi_geo_mcp.schemas.vegetation import MAX_NDVI_AREA_KM2, MAX_NDVI_DAYS
    from fi_geo_mcp.server import HttpOptions
    from fi_geo_mcp.tools.vegetation import MAX_AREA_VERTICES

    mib = 1024 * 1024
    timeout = _Settings.model_fields["nls_timeout_seconds"].default
    caps = [
        (
            "Rows per list",
            "`limit` up to 25 per call (10 per layer in `get_site_constraints_fi`); "
            "`truncated: true` and `result_status: truncated` tell you there is more.",
        ),
        (
            "Point + radius",
            "`around.radius_m` up to 5,000 m. Only features within that distance count, each "
            "with `distance_m`; `shape: square` searches the square around the point instead.",
        ),
        ("Property parcels", f"Up to {MAX_PARCELS} parcels per call."),
        ("Terrain area", f"Bounding box sides up to {MAX_TERRAIN_SIDE_M / 1000:g} km."),
        (
            "Vegetation index",
            f"Area up to {MAX_NDVI_AREA_KM2:g} km², {MAX_AREA_VERTICES} vertices, "
            f"{MAX_NDVI_DAYS} days per request.",
        ),
        (
            "Geometry operations",
            f"Up to {MAX_INPUT_VERTICES:,} input vertices; buffers up to {MAX_BUFFER_M:,} m.",
        ),
        (
            "Maps and exports",
            f"Up to {MAX_OUTPUT_FEATURES} features, {MAX_OUTPUT_VERTICES:,} "
            f"vertices and {MAX_OUTPUT_CHARS // mib} MB of output.",
        ),
        (
            "Upstream response",
            f"Responses over {MAX_UPSTREAM_RESPONSE_BYTES // mib} MB are "
            "refused (`UPSTREAM_RESPONSE_TOO_LARGE`).",
        ),
        ("Upstream timeout", f"{timeout:g} s per request by default (`NLS_TIMEOUT_SECONDS`)."),
        (
            "HTTP request body",
            f"Up to {HttpOptions.max_request_body_size // mib} MB (streamable HTTP).",
        ),
    ]
    statuses = [
        ("found", "Matching features are listed."),
        (
            "none_found",
            "The source covers the area and records nothing matching there. That is what "
            "the register holds, not a field survey.",
        ),
        (
            "not_mapped",
            "The source does not map the area, for example unmapped built-up land on the soil "
            "map or no flood hazard map. Missing features are unknown, not absent.",
        ),
        ("partial", "A layer failed (see `warnings`); the result is incomplete."),
        (
            "truncated",
            "More features match than were returned. Narrow the area, pick categories or "
            "raise `limit`.",
        ),
    ]
    quotas = [
        (
            "National Land Survey",
            "Limits apply to your personal key and are set by NLS. When "
            "NLS answers HTTP 429 the tool returns `RATE_LIMITED` with `retry_after_seconds`.",
        ),
        (
            "Copernicus Data Space",
            "Per account: 10,000 requests and 10,000 processing units a "
            "month, 300 a minute, shared by all Sentinel Hub APIs (Copernicus quota page).",
        ),
        (
            "FMI, SYKE, Metsäkeskus, Museovirasto, GTK, Luke, avoindata",
            "Open services without "
            "a key; no published per-user quota. Heavy use can still be throttled upstream.",
        ),
    ]
    body = f"""    <section class="section" aria-labelledby="lp-title">
      <div class="container">
        <p class="eyebrow">Reference</p>
        <h1 id="lp-title">Limits, privacy and versioning</h1>
        <p class="section-intro">
          What a single call can return, which quotas belong to you, what the server logs and
          keeps, and what changes between versions. The numbers on this page are read from the
          server's code when the page is generated.
        </p>
      </div>
    </section>
    <section class="section" aria-labelledby="results">
      <div class="container">
        <h2 id="results">Reading area results</h2>
        <p>Every area tool returns <code>result_status</code>, <code>limitations</code> (plain
        statements of what the result does not establish) and <code>search_area</code>.</p>
        <div class="table-wrap"><table class="ref-table">
          <thead><tr><th>result_status</th><th>Meaning</th></tr></thead>
          <tbody>
{_rows(statuses)}
          </tbody>
        </table></div>
      </div>
    </section>
    <section class="section section-sheet" aria-labelledby="limits">
      <div class="container">
        <h2 id="limits">Limits per call</h2>
        <div class="table-wrap"><table class="ref-table">
          <thead><tr><th>What</th><th>Limit</th></tr></thead>
          <tbody>
{_rows(caps)}
          </tbody>
        </table></div>
        <h2 id="quotas">Upstream quotas</h2>
        <p>Keys are always yours, so quotas count against your own account, never a shared one.</p>
        <div class="table-wrap"><table class="ref-table">
          <thead><tr><th>Provider</th><th>Quota</th></tr></thead>
          <tbody>
{_rows(quotas)}
          </tbody>
        </table></div>
        <p>The server does not retry failed requests on its own, except one retry of a
        heritage layer that rejects the page-size parameter.</p>
      </div>
    </section>
    <section class="section" aria-labelledby="privacy">
      <div class="container">
        <h2 id="privacy">Privacy and security</h2>
        <h3>Your keys</h3>
        <ul>
          <li>Locally (stdio) your NLS key and Copernicus client are read from the server's
          environment. Over HTTP each caller sends them as request headers
          (<code>X-NLS-API-Key</code>, <code>X-Copernicus-Client-Id</code>,
          <code>X-Copernicus-Client-Secret</code>), and they are used only for that request.</li>
          <li>The server never falls back to a key of its own unless the operator explicitly
          starts it with <code>--allow-env-key-fallback</code>.</li>
          <li>Keys are sent to NLS in the Authorization header, not in URLs, and are replaced
          with <code>[REDACTED]</code> in error messages, logs and <code>provenance</code>.</li>
        </ul>
        <h3>What is logged</h3>
        <ul>
          <li>Logs go to standard error only. For each upstream request they record the
          operation name, HTTP status and duration.</li>
          <li>For a failed call they record the tool name and its error message (secrets
          removed); for invalid arguments, only the names of the rejected fields.</li>
          <li>Request URLs, coordinates, search text and keys are not logged. The server keeps
          no database and stores nothing between calls.</li>
        </ul>
        <h3>What leaves your machine</h3>
        <ul>
          <li>Each tool call sends the area or place you asked about to the provider that
          holds the data (listed per tool on the <a href="./tools.html">tool reference</a>).
          Those providers see the request and your IP address, under their own terms.</li>
          <li>Offline tools (coordinate transforms, geometry, maps, export, CRS reference)
          make no network requests.</li>
        </ul>
        <h3>No personal data</h3>
        <ul>
          <li>Property lookups return parcel boundaries and identifiers only. Owner names and
          contact details are not part of the open data and are never returned.</li>
          <li>Metsäkeskus open data contains no forest owner personal or contact data.</li>
        </ul>
        <h3>This documentation site</h3>
        <ul>
          <li>Page views on this site are counted with
          <a href="https://www.goatcounter.com/" rel="noopener">GoatCounter</a>. It sets no
          cookies and does not store IP addresses or browser user-agent strings; it records the
          page, the referring site, and the browser, operating system, screen size and location
          (country or region) worked out from them.</li>
          <li>The count covers this website only. The MCP server sends nothing about your
          tool calls to anyone but the data providers above.</li>
        </ul>
        <p>Report a security issue privately through
        <a href="https://github.com/david-adegbola/fi-geo-mcp/security/advisories/new"
        rel="noopener">GitHub's private vulnerability reporting</a>, not in a public issue.
        See <a href="https://github.com/david-adegbola/fi-geo-mcp/blob/main/SECURITY.md"
        rel="noopener">SECURITY.md</a>.</p>
      </div>
    </section>
    <section class="section section-sheet" aria-labelledby="versioning">
      <div class="container">
        <h2 id="versioning">Versioning</h2>
        <p>fi-geo-mcp follows <a href="https://semver.org/" rel="noopener">Semantic
        Versioning</a>. The public interface is the tool names, their parameters and their
        returned fields, the resources and the prompts.</p>
        <ul>
          <li><strong>Patch</strong> (1.2.x): fixes only; no interface change.</li>
          <li><strong>Minor</strong> (1.x): new tools, new optional parameters and new returned
          fields. Existing tools, required parameters and fields are not removed or renamed,
          and their meaning does not change.</li>
          <li><strong>Major</strong> (2.0): anything that could break a saved workflow. A
          deprecation is announced in the changelog at least one minor release before
          removal.</li>
          <li>Upstream providers change their data and services on their own schedule. When a
          provider breaks a tool, the fix ships as a patch and the
          <a href="https://github.com/david-adegbola/fi-geo-mcp/blob/main/CHANGELOG.md"
          rel="noopener">changelog</a> says what changed in the answers.</li>
        </ul>
      </div>
    </section>"""
    return _page(
        filename="limits.html",
        title="Limits, privacy and versioning",
        description=(
            "Per-call limits, upstream quotas, what fi-geo-mcp logs and sends, how keys are "
            "handled, and the versioning promise."
        ),
        body=body,
    )


# --- Worked examples (from examples/recordings, written by examples/replay.py) -----------

_SPECIES = {"1": "pine", "2": "spruce", "3": "silver birch", "4": "downy birch"}


def _num(value: float, spec: str, lang: str) -> str:
    """Format a number; Finnish and Swedish use a decimal comma."""
    text = format(value, spec)
    return text if lang == "en" else text.replace(".", ",")


def _term(word: str, lang: str) -> str:
    return TERMS[lang].get(word, word)


def _yes(flag: bool, lang: str = "en") -> str:
    return TEMPLATES[lang]["yes" if flag else "no"]


def _summ_constraints(r: dict[str, Any], lang: str = "en") -> list[str]:
    t = TEMPLATES[lang]
    flags = r["flags"]
    names = list(dict.fromkeys(site["name"] for site in r["heritage_sites"]))
    more = t["heritage_more"] if r["truncated"].get("heritage_sites") else ""
    lines = [
        t["heritage"].format(
            flag=_yes(flags["heritage_site"], lang), names=", ".join(names), more=more
        )
    ]
    for zone in r["flood_zones_1_100a"]:
        if zone["intersects"]:
            lines.append(
                t["flood_zone_100"].format(
                    flood_type=_term(zone["flood_type"], lang),
                    depths=", ".join(zone["depth_classes"]),
                )
            )
    for key in ("protected_area", "key_habitat", "groundwater_area", "watercourse"):
        if not flags[key]:
            lines.append(t["none_in_area"].format(label=t[f"label_{key}"]))
    return lines


def _summ_soil(r: dict[str, Any], lang: str = "en") -> list[str]:
    kinds = ", ".join(f"{_term(k, lang)} ({v})" for k, v in r["class_counts"].items())
    return [
        TEMPLATES[lang]["soil"].format(
            scale=r["scale"], count=r["count"], kinds=kinds, peat=_yes(r["peat_present"], lang)
        )
    ]


def _summ_stands(r: dict[str, Any], lang: str = "en") -> list[str]:
    t = TEMPLATES[lang]
    stands = r["stands"]
    area = sum(st.get("area_ha") or 0 for st in stands)
    vols = [st["volume_m3_per_ha"] for st in stands if st.get("volume_m3_per_ha") is not None]
    species: dict[str, int] = {}
    for st in stands:
        code = str(st.get("main_tree_species"))
        name = (
            _term(_SPECIES[code], lang)
            if code in _SPECIES
            else t["species_code"].format(code=st.get("main_tree_species"))
        )
        species[name] = species.get(name, 0) + 1
    ranked = sorted(species.items(), key=lambda kv: -kv[1])
    code_word = t["species_code"].split(" ")[0]
    mix = ", ".join(f"{k}: {v}" if k.startswith(code_word) else f"{k} {v}" for k, v in ranked)
    line = t["stands"].format(count=r["count"], area=_num(area, ".1f", lang), mix=mix)
    if vols:
        median = sorted(vols)[len(vols) // 2]
        line += t["stands_volume"].format(
            low=_num(min(vols), ".0f", lang),
            high=_num(max(vols), ".0f", lang),
            median=_num(median, ".0f", lang),
        )
    return [line]


def _summ_inventory(r: dict[str, Any], lang: str = "en") -> list[str]:
    t = TEMPLATES[lang]
    if r["status"] != "forestry_land":
        status = TERMS[lang].get(r["status"], r["status"].replace("_", " "))
        return [t["inventory_status"].format(status=status)]
    st, vol = r["stand"], r["volume_m3_ha"]
    return [
        t["inventory"].format(
            window=r["window_size_m"],
            volume=_num(vol["total"], ".0f", lang),
            species=_term(r["dominant_species"], lang),
            age=_num(st["age_years"], ".0f", lang),
            height=_num(st["mean_height_m"], ".0f", lang),
            site=_term(r["site_fertility_class"]["label"], lang),
        ),
        t["inventory_caveat"],
    ]


def _summ_habitats(r: dict[str, Any], lang: str = "en") -> list[str]:
    t = TEMPLATES[lang]
    area = sum(h.get("area_ha") or 0 for h in r["habitats"])
    return [
        t["habitats"].format(count=r["count"], area=_num(area, ".1f", lang))
        if r["count"]
        else t["habitats_none"]
    ]


def _summ_notices(r: dict[str, Any], lang: str = "en") -> list[str]:
    live = sum(1 for n in r["notices"] if n.get("in_force"))
    more = "+" if r["truncated"] else ""
    return [TEMPLATES[lang]["notices"].format(count=r["count"], more=more, live=live)]


def _summ_flood(r: dict[str, Any], lang: str = "en") -> list[str]:
    t = TEMPLATES[lang]
    lines = [t["groundwater"].format(count=len(r["groundwater_areas"]) or t["none"])]
    mapped = ", ".join(f"{_term(k, lang)}: {v}" for k, v in r["flood_mapped"].items()) or t["none"]
    lines.append(t["flood_mapped"].format(mapped=mapped))
    hits = [z for z in r["flood_zones"] if z["intersects"]]
    lines += [
        t["flood_zone"].format(
            years=z["return_period_years"],
            flood_type=_term(z["flood_type"], lang),
            depths=", ".join(z["depth_classes"]),
        )
        for z in hits
    ]
    lines += [t["flood_risk_area"].format(name=a["name"]) for a in r["flood_risk_areas"]]
    return lines


def _summ_weather(r: dict[str, Any], lang: str = "en") -> list[str]:
    obs = [o for o in r["daily_observations"] if o.get("mean_temp_c") is not None]
    rain = sum(o.get("precipitation_mm") or 0 for o in obs)
    temps = [o["mean_temp_c"] for o in obs]
    return [
        TEMPLATES[lang]["weather"].format(
            km=_num(r["station"]["distance_km"], "", lang),
            snow=_num(r["latest_snow_depth_cm"], "g", lang),
            low=_num(min(temps), "g", lang),
            high=_num(max(temps), "g", lang),
            rain=_num(rain, ".1f", lang),
            days=len(obs),
        )
    ]


def _summarise(tool: str, r: dict[str, Any], lang: str = "en") -> list[str]:
    """Tool-specific findings, then what the result establishes (area tools only).

    Limitations come from the server in English, so translated pages show the status only;
    the generic "Searched within N m" line is left out because the call shows the radius.
    """
    lines = _SUMMARIES[tool](r, lang)
    if r.get("result_status"):
        lines.append(TEMPLATES[lang]["status"].format(status=r["result_status"]))
        if lang == "en":
            lines += [
                item
                for item in r.get("limitations") or []
                if not item.startswith("Searched within")
            ]
    return lines


_SUMMARIES = {
    "get_site_constraints_fi": _summ_constraints,
    "query_soil_fi": _summ_soil,
    "query_forest_stands_fi": _summ_stands,
    "get_forest_inventory_fi": _summ_inventory,
    "query_key_habitats_fi": _summ_habitats,
    "query_harvest_notices_fi": _summ_notices,
    "query_groundwater_flood_fi": _summ_flood,
    "get_ground_conditions_fi": _summ_weather,
}


def render_examples(recordings: list[dict[str, Any]]) -> dict[str, str]:
    files: dict[str, str] = {}
    sections = []
    toc = []
    for rec in recordings:
        rid = rec["id"]
        toc.append(f'          <li><a href="#{rid}">{escape(rec["title"])}</a></li>')
        calls = "\n".join(
            f'          <li><a href="./tools.html#{st["tool"]}"><code>{st["tool"]}</code></a> '
            f'<code class="args">{escape(json.dumps(st["arguments"], ensure_ascii=False))}'
            "</code></li>"
            for st in rec["steps"]
        )
        findings = "\n".join(
            f"          <li>{_inline(line)}</li>"
            for st in rec["steps"]
            for line in _summarise(st["tool"], st["result"])
        )
        provs = [st["result"].get("provenance") or {} for st in rec["steps"]]
        sources = sorted({src for pv in provs for src in pv.get("sources", [])})
        retrieved = min((pv["retrieved_at"] for pv in provs if pv.get("retrieved_at")), default="")
        version = next((pv["server_version"] for pv in provs if pv.get("server_version")), "")
        source_links = ", ".join(f'<a href="./datasets.html#{src}">{src}</a>' for src in sources)
        map_html = ""
        if rec.get("svg"):
            files[f"examples/{rid}.svg"] = rec["svg"]
            map_html = (
                f'        <figure class="ex-map"><img src="./examples/{rid}.svg" '
                f'alt="Map drawn by render_map_fi for: {escape(rec["title"])}" loading="lazy">'
                f"<figcaption>Drawn by <code>render_map_fi</code> from the answers above."
                f"</figcaption></figure>"
            )
        raw = "\n".join(
            f"        <details><summary>Full answer from <code>{st['tool']}</code></summary>\n"
            f'        <pre class="ref-code"><code>'
            f"{escape(json.dumps(st['result'], indent=2, ensure_ascii=False))}</code></pre>\n"
            f"        </details>"
            for st in rec["steps"]
        )
        sections.append(
            f"""    <section class="section ref-dataset" aria-labelledby="{rid}">
      <div class="container">
        <h2 id="{rid}">{escape(rec["title"])}</h2>
        <blockquote class="ex-question"><p><strong>You ask:</strong>
        {escape(rec["question"])}</p></blockquote>
        <h3>The assistant calls</h3>
        <ol class="ex-calls">
{calls}
        </ol>
        <h3>What the data says</h3>
        <ul>
{findings}
        </ul>
{map_html}
        <p class="muted">Recorded {escape(retrieved)} with fi-geo-mcp {escape(version)}, no API
        key. Sources: {source_links}.</p>
{raw}
      </div>
    </section>"""
        )
    body = f"""    <section class="section" aria-labelledby="ex-title">
      <div class="container">
        <p class="eyebrow">Worked examples · recorded from the live server</p>
        <h1 id="ex-title">Worked examples</h1>
        <p class="section-intro">
          Real questions, the tool calls an assistant makes, and the answers the providers
          returned, recorded without an API key. Re-run them yourself with
          <code>docker compose run -T --rm --no-deps fi-geo-mcp python examples/replay.py</code>
          (or <code>python examples/replay.py</code> in a checkout with fi-geo-mcp installed);
          answers change as the providers update their data.
        </p>
        <ul class="next-list">
{chr(10).join(toc)}
        </ul>
      </div>
    </section>
{chr(10).join(sections)}"""
    files["examples.html"] = _page(
        filename="examples.html",
        title="Worked examples",
        description=(
            "Recorded questions, tool calls, answers and maps from fi-geo-mcp, with a replay "
            "script to reproduce them."
        ),
        body=body,
    )
    return files


def render_examples_translated(recordings: list[dict[str, Any]], lang: str) -> str:
    """The examples gallery in Finnish or Swedish: questions, calls and findings, no raw JSON."""
    ui = UI[lang]
    sections, toc = [], []
    for rec in recordings:
        rid = rec["id"]
        text = SCENARIOS[lang][rid]
        toc.append(f'          <li><a href="#{rid}">{escape(text["title"])}</a></li>')
        calls = "\n".join(
            f'          <li><a href="../tools.html#{st["tool"]}" lang="en"><code>{st["tool"]}'
            f'</code></a> <code class="args">'
            f"{escape(json.dumps(st['arguments'], ensure_ascii=False))}</code></li>"
            for st in rec["steps"]
        )
        findings = "\n".join(
            f"          <li>{_inline(line)}</li>"
            for st in rec["steps"]
            for line in _summarise(st["tool"], st["result"], lang)
        )
        provs = [st["result"].get("provenance") or {} for st in rec["steps"]]
        sources = sorted({src for pv in provs for src in pv.get("sources", [])})
        retrieved = min((pv["retrieved_at"] for pv in provs if pv.get("retrieved_at")), default="")
        version = next((pv["server_version"] for pv in provs if pv.get("server_version")), "")
        source_links = ", ".join(
            f'<a href="../datasets.html#{src}" lang="en">{src}</a>' for src in sources
        )
        map_html = (
            f'        <figure class="ex-map"><img src="../examples/{rid}.svg" '
            f'alt="{escape(text["title"])}" loading="lazy"></figure>'
            if rec.get("svg")
            else ""
        )
        recorded = ui["ex_recorded"].format(
            retrieved=escape(retrieved), version=escape(version), sources=source_links
        )
        sections.append(
            f"""    <section class="section ref-dataset" aria-labelledby="{rid}">
      <div class="container">
        <h2 id="{rid}">{escape(text["title"])}</h2>
        <blockquote class="ex-question"><p><strong>{ui["ex_you_ask"]}</strong>
        {escape(text["question"])}</p></blockquote>
        <h3>{ui["ex_calls"]}</h3>
        <ol class="ex-calls">
{calls}
        </ol>
        <h3>{ui["ex_findings"]}</h3>
        <ul>
{findings}
        </ul>
{map_html}
        <p class="muted">{recorded}</p>
      </div>
    </section>"""
        )
    body = f"""    <section class="section" aria-labelledby="ex-title">
      <div class="container">
        <p class="eyebrow">{ui["ex_eyebrow"]}</p>
        <h1 id="ex-title">{ui["ex_title"]}</h1>
        <p class="section-intro">
          {ui["ex_intro"]}
        </p>
        <ul class="next-list">
{chr(10).join(toc)}
        </ul>
      </div>
    </section>
{chr(10).join(sections)}"""
    return _page(
        filename=f"{lang}/examples.html",
        title=ui["ex_title"],
        description=ui["ex_description"],
        body=body,
        lang=lang,
    )


def render_translations(recordings: list[dict[str, Any]]) -> dict[str, str]:
    """site/fi/ and site/sv/: a landing page and the examples gallery per language."""
    files: dict[str, str] = {}
    for lang in LANGS:
        files[f"{lang}/index.html"] = _page(
            filename=f"{lang}/index.html",
            title=UI[lang]["home_title"],
            description=UI[lang]["home_description"],
            body=render_home_body(lang),
            lang=lang,
        )
        files[f"{lang}/examples.html"] = render_examples_translated(recordings, lang)
    return files


def load_recordings(directory: Path = RECORDINGS_DIR) -> list[dict[str, Any]]:
    order = ["plot-screening-senaatintori", "forest-check-koli", "flood-soil-senaatintori"]
    recordings = []
    for rid in order:
        rec = json.loads((directory / f"{rid}.json").read_text(encoding="utf-8"))
        svg = directory / f"{rid}.svg"
        if svg.exists():
            rec["svg"] = svg.read_text(encoding="utf-8")
        recordings.append(rec)
    return recordings


GEOPANDAS_EXAMPLE = RECORDINGS_DIR.parent / "integrations" / "geopandas_import.py"


def render_guides_page() -> str:
    snippet = GEOPANDAS_EXAMPLE.read_text(encoding="utf-8").split('"""', 2)[2].strip()
    compose = """services:
  fi-geo-mcp:
    image: ghcr.io/david-adegbola/fi-geo-mcp:1.3
    command: ["--transport", "streamable-http"]
    ports:
      - "127.0.0.1:8000:8000"      # publish only to the reverse proxy
    environment:
      MCP_ALLOWED_HOSTS: '["mcp.example.org"]'   # the host name clients use
      FI_GEO_TOOLSETS: forest,environment        # optional; core is always on
    restart: unless-stopped"""
    client = """{
  "mcpServers": {
    "fi-geo-mcp": {
      "type": "http",
      "url": "https://mcp.example.org/mcp",
      "headers": { "X-NLS-API-Key": "each-person's-own-key" }
    }
  }
}"""
    body = f"""    <section class="section" aria-labelledby="gd-title">
      <div class="container">
        <p class="eyebrow">Guides</p>
        <h1 id="gd-title">Use the results in GIS tools, or host for a team</h1>
        <p class="section-intro">
          <code>export_fi</code> turns features from any tool into GeoJSON or CSV. This page
          shows how to open those files in QGIS and geopandas without losing the coordinate
          system, and how to run one fi-geo-mcp server for a team.
        </p>
        <ul class="next-list">
          <li><a href="#crs-first">One thing to know first: which coordinate system</a></li>
          <li><a href="#qgis">QGIS</a></li>
          <li><a href="#geopandas">geopandas</a></li>
          <li><a href="#team">Host one server for a team</a></li>
        </ul>
      </div>
    </section>
    <section class="section section-sheet" aria-labelledby="crs-first">
      <div class="container">
        <h2 id="crs-first">One thing to know first: which coordinate system</h2>
        <p><code>export_fi</code> writes WGS84 (EPSG:4326) by default, which every GIS tool
        reads correctly. If you ask for <code>output_crs: "EPSG:3067"</code>, the coordinates
        are in metres (ETRS-TM35FIN), but GeoJSON has no standard way to say so: the file
        carries no CRS tag and tools will assume WGS84 unless you tell them otherwise. The
        answer's <code>notes</code> says this too. CSV files hold geometry as WKT text in a
        <code>geometry_wkt</code> column, in whichever CRS you exported.</p>
        <p><strong>Simplest:</strong> keep the default WGS84 and let the GIS tool reproject.</p>
      </div>
    </section>
    <section class="section" aria-labelledby="qgis">
      <div class="container">
        <h2 id="qgis">QGIS</h2>
        <ol class="ex-calls">
          <li>Ask your assistant to export the features, for example "export those stands
          with <code>export_fi</code> as GeoJSON", and save the <code>content</code> as
          <code>stands.geojson</code>.</li>
          <li><strong>GeoJSON:</strong> drag the file onto the map, or use
          <em>Layer ▸ Add Layer ▸ Add Vector Layer…</em>.</li>
          <li><strong>GeoJSON exported as EPSG:3067:</strong> after adding it, right-click the
          layer ▸ <em>Layer CRS ▸ Set Layer CRS…</em> and choose EPSG:3067.</li>
          <li><strong>CSV:</strong> <em>Layer ▸ Add Layer ▸ Add Delimited Text Layer…</em>;
          under <em>Geometry Definition</em> choose <em>Well known text (WKT)</em>, field
          <code>geometry_wkt</code>, and set the geometry CRS to the one you exported
          (EPSG:4326 by default).</li>
          <li>For measuring in metres, set the project CRS to EPSG:3067
          (<em>Project ▸ Properties ▸ CRS</em>); QGIS reprojects layers on the fly.</li>
        </ol>
        <p><code>render_map_fi</code> maps are standalone SVG files: open them in a browser
        or edit them in Inkscape.</p>
      </div>
    </section>
    <section class="section section-sheet" aria-labelledby="geopandas">
      <div class="container">
        <h2 id="geopandas">geopandas</h2>
        <p>Tested on real <code>export_fi</code> output (forest stands near Koli). The
        EPSG:3067 route and the WGS84 route give the same positions to under a millimetre.
        The file is <a href="https://github.com/david-adegbola/fi-geo-mcp/blob/main/examples/integrations/geopandas_import.py"
        rel="noopener"><code>examples/integrations/geopandas_import.py</code></a>.</p>
        <pre class="ref-code"><code>{escape(snippet)}</code></pre>
      </div>
    </section>
    <section class="section" aria-labelledby="team">
      <div class="container">
        <h2 id="team">Host one server for a team</h2>
        <p>One container can serve a whole team over streamable HTTP. It holds no keys of its
        own: each person sends their own NLS key (and Copernicus client, if they use the
        vegetation index) as request headers, so quotas stay personal.</p>
        <h3>Run it</h3>
        <pre class="ref-code"><code>{escape(compose)}</code></pre>
        <ul>
          <li>Put it behind an HTTPS reverse proxy (Caddy, nginx, Traefik) and forward
          <code>/mcp</code> and <code>/health</code>.</li>
          <li><code>MCP_ALLOWED_HOSTS</code> must list the host name in the
          <code>Host</code> header clients send; other host names get HTTP 421 (DNS-rebinding
          protection).</li>
          <li>The server is stateless (no sessions, no database), so you can run several
          copies behind the proxy.</li>
          <li><code>/health</code> returns the version; the image has a built-in health
          check.</li>
        </ul>
        <h3>Who can reach it</h3>
        <p>The server has no user accounts of its own. Keep it on a private network or VPN,
        or turn on bearer-token authentication (<code>MCP_AUTH_REQUIRED=true</code> with
        <code>AUTH0_ISSUER_URL</code>, <code>AUTH0_AUDIENCE</code> and
        <code>MCP_RESOURCE_URL</code>); the deployment notes in
        <a href="https://github.com/david-adegbola/fi-geo-mcp/blob/main/docs/DEPLOYMENT_HANDOFF.md"
        rel="noopener">DEPLOYMENT_HANDOFF.md</a> walk through it. Never set
        <code>--allow-env-key-fallback</code> on a shared server: it would let everyone use
        the server's own key.</p>
        <h3>Connect each person's client</h3>
        <pre class="ref-code"><code>{escape(client)}</code></pre>
        <p>Members can load fewer tools by adding <code>?toolsets=forest</code> to the URL;
        see <a href="./limits.html">limits and privacy</a> for what the server logs.</p>
      </div>
    </section>"""
    return _page(
        filename="guides.html",
        title="Guides: QGIS, geopandas and team hosting",
        description=(
            "Open fi-geo-mcp exports in QGIS and geopandas with the right coordinate system, "
            "and host one server for a team with per-person keys."
        ),
        body=body,
    )


def render_all() -> dict[str, str]:
    tools, answers = asyncio.run(_collect_tools())
    recordings = load_recordings()
    return {
        "tools.html": render_tools_page(tools, answers),
        "datasets.html": render_datasets_page(),
        "limits.html": render_limits_page(),
        "guides.html": render_guides_page(),
        **render_examples(recordings),
        **render_translations(recordings),
    }


def main(argv: list[str] | None = None) -> None:
    out_dir = Path((argv or sys.argv[1:] or ["site"])[0])
    for filename, content in render_all().items():
        target = out_dir / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        print(f"wrote {out_dir / filename}", file=sys.stderr)


if __name__ == "__main__":
    main()
