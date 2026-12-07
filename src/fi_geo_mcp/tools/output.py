"""Handlers for render_map_fi (static SVG map) and export_fi (GeoJSON/CSV text)."""

from __future__ import annotations

import csv
import io
import json
from typing import Any
from xml.sax.saxutils import escape

import shapely
from shapely.geometry import mapping
from shapely.geometry.base import BaseGeometry

from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.output import (
    MAX_OUTPUT_CHARS,
    MAX_OUTPUT_VERTICES,
    ExportInput,
    ExportOutput,
    GeoJSONFeature,
    RenderMapInput,
    RenderMapOutput,
)
from fi_geo_mcp.tools._common import parse_input
from fi_geo_mcp.tools.geoprocessing import geometry_in_crs, parse_geometry_metric

PALETTE = ("#1b7837", "#2166ac", "#b2182b", "#e08214", "#762a83", "#35978f")
_SCALE_STEPS_M = (10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10_000, 20_000, 50_000, 100_000)
_MIN_EXTENT_M = 500.0
_MAX_HEIGHT = 1600
_CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


class OutputTooLargeError(FiGeoError):
    code = "INVALID_INPUT"


def _parse_features(features: list[GeoJSONFeature], crs: Any) -> list[BaseGeometry]:
    counter: list[tuple[float, float]] = []
    return [parse_geometry_metric(f.geometry, crs, counter, MAX_OUTPUT_VERTICES) for f in features]


def _check_size(text: str) -> str:
    if len(text) > MAX_OUTPUT_CHARS:
        raise OutputTooLargeError(
            f"Output is {len(text)} characters; the limit is {MAX_OUTPUT_CHARS}. "
            "Send fewer or simpler features."
        )
    return text


# --------------------------------------------------------------------------- render_map_fi


class _Projector:
    def __init__(self, bounds: tuple[float, float, float, float], width: int, top: int) -> None:
        min_x, min_y, max_x, max_y = bounds
        dx, dy = max_x - min_x, max_y - min_y
        if dx < _MIN_EXTENT_M:
            min_x, max_x = min_x - (_MIN_EXTENT_M - dx) / 2, max_x + (_MIN_EXTENT_M - dx) / 2
        if dy < _MIN_EXTENT_M:
            min_y, max_y = min_y - (_MIN_EXTENT_M - dy) / 2, max_y + (_MIN_EXTENT_M - dy) / 2
        pad_x, pad_y = (max_x - min_x) * 0.05, (max_y - min_y) * 0.05
        self.bounds = (min_x - pad_x, min_y - pad_y, max_x + pad_x, max_y + pad_y)
        self.scale = min(
            width / (self.bounds[2] - self.bounds[0]),
            (_MAX_HEIGHT - top) / (self.bounds[3] - self.bounds[1]),
        )
        self.width = width
        self.map_height = round((self.bounds[3] - self.bounds[1]) * self.scale)
        self.top = top

    def xy(self, x: float, y: float) -> str:
        px = (x - self.bounds[0]) * self.scale
        py = self.top + (self.bounds[3] - y) * self.scale
        return f"{px:.1f},{py:.1f}"


def _ring_path(coords: Any, proj: _Projector) -> str:
    points = [proj.xy(x, y) for x, y, *_ in coords]
    return "M" + " L".join(points) + " Z"


def _svg_geometry(geom: BaseGeometry, proj: _Projector, color: str) -> list[str]:
    gtype = geom.geom_type
    if gtype.startswith("Multi") or gtype == "GeometryCollection":
        return [part for g in geom.geoms for part in _svg_geometry(g, proj, color)]
    if gtype == "Polygon":
        rings = [geom.exterior.coords, *(r.coords for r in geom.interiors)]
        d = " ".join(_ring_path(r, proj) for r in rings)
        return [
            f'<path d="{d}" fill="{color}" fill-opacity="0.3" stroke="{color}" '
            'stroke-width="1.5" fill-rule="evenodd"/>'
        ]
    if gtype == "LineString":
        pts = " ".join(proj.xy(x, y) for x, y, *_ in geom.coords)
        return [f'<polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2"/>']
    if gtype == "Point":
        cx, cy = proj.xy(geom.x, geom.y).split(",")
        return [
            f'<circle cx="{cx}" cy="{cy}" r="4.5" fill="{color}" stroke="#fff" stroke-width="1"/>'
        ]
    return []


def _scale_bar(proj: _Projector, y: float) -> list[str]:
    target_m = (proj.bounds[2] - proj.bounds[0]) / 5
    length_m = max((s for s in _SCALE_STEPS_M if s <= target_m), default=_SCALE_STEPS_M[0])
    px = length_m * proj.scale
    label = f"{length_m // 1000} km" if length_m >= 1000 else f"{length_m} m"
    return [
        f'<rect x="10" y="{y:.1f}" width="{px:.1f}" height="5" fill="#222"/>',
        f'<text x="{14 + px:.1f}" y="{y + 6:.1f}" font-size="11">{label}</text>',
    ]


def render_map(req: RenderMapInput) -> RenderMapOutput:
    geoms = _parse_features(req.features, req.crs)
    min_x = min(g.bounds[0] for g in geoms)
    min_y = min(g.bounds[1] for g in geoms)
    max_x = max(g.bounds[2] for g in geoms)
    max_y = max(g.bounds[3] for g in geoms)
    top = 30 if req.title else 0
    proj = _Projector((min_x, min_y, max_x, max_y), req.width, top)
    attributions = req.attributions or []
    footer = 22 + 14 * max(1, len(attributions))
    height = top + proj.map_height + footer
    width = req.width

    body: list[str] = []
    labels: list[str] = []
    for index, (feature, geom) in enumerate(zip(req.features, geoms, strict=True)):
        color = PALETTE[index % len(PALETTE)]
        body.extend(_svg_geometry(geom, proj, color))
        label = (feature.properties or {}).get(req.label_property)
        if label not in (None, "") and not geom.is_empty:
            anchor = geom.representative_point()
            lx, ly = proj.xy(anchor.x, anchor.y).split(",")
            labels.append(
                f'<text x="{lx}" y="{float(ly) - 7:.1f}" font-size="11" text-anchor="middle" '
                'stroke="#fff" stroke-width="3" paint-order="stroke">'
                f"{escape(str(label)[:60])}</text>"
            )

    map_bottom = top + proj.map_height
    parts = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="sans-serif">',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        f'<rect y="{top}" width="{width}" height="{proj.map_height}" fill="#f4f1ea"/>',
    ]
    if req.title:
        title = escape(req.title)
        parts.append(f'<text x="10" y="21" font-size="16" font-weight="bold">{title}</text>')
    parts.extend(body)
    parts.extend(labels)
    nx = width - 20
    parts.append(
        f'<path d="M{nx},{top + 10} L{nx - 6},{top + 26} L{nx},{top + 22} L{nx + 6},{top + 26} Z" '
        'fill="#222"/>'
    )
    parts.append(f'<text x="{nx}" y="{top + 40}" font-size="11" text-anchor="middle">N</text>')
    parts.extend(_scale_bar(proj, map_bottom + 8))
    texts = [*attributions, "Projection ETRS-TM35FIN (EPSG:3067). Rendered by fi-geo-mcp."]
    for i, text in enumerate(texts):
        y = map_bottom + 30 + 13 * i
        parts.append(f'<text x="10" y="{y}" font-size="10" fill="#444">{escape(text[:300])}</text>')
    parts.append("</svg>")
    svg = _check_size("\n".join(parts))
    notes = [] if attributions else ["No attributions given: add each source's attribution."]
    return RenderMapOutput(
        svg=svg,
        width=width,
        height=height,
        feature_count=len(geoms),
        bbox_tm35fin=[round(v, 1) for v in proj.bounds],
        notes=notes,
    )


# --------------------------------------------------------------------------- export_fi


def _csv_cell(value: Any) -> str:
    if value is None:
        return ""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    if text.startswith(_CSV_FORMULA_PREFIXES):
        text = "'" + text  # neutralise spreadsheet formula injection
    return text


def export(req: ExportInput) -> ExportOutput:
    geoms = [geometry_in_crs(g, req.output_crs) for g in _parse_features(req.features, req.crs)]
    notes: list[str] = []
    if req.format == "geojson":
        doc = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "geometry": mapping(g),
                    "properties": f.properties or {},
                }
                for f, g in zip(req.features, geoms, strict=True)
            ],
        }
        if req.output_crs != "EPSG:4326":
            notes.append("RFC 7946 GeoJSON assumes EPSG:4326; these coordinates are EPSG:3067.")
        content = json.dumps(doc, ensure_ascii=False)
        mime, ext = "application/geo+json", "geojson"
    else:
        columns: list[str] = []
        for feature in req.features:
            for key in feature.properties or {}:
                if key not in columns and key != "geometry_wkt":
                    columns.append(key)
        if len(columns) > 50:
            notes.append(f"Only the first 50 of {len(columns)} property columns were kept.")
            columns = columns[:50]
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow([*columns, "geometry_wkt"])
        precision = 7 if req.output_crs == "EPSG:4326" else 3
        for feature, geom in zip(req.features, geoms, strict=True):
            props = feature.properties or {}
            wkt = shapely.to_wkt(geom, rounding_precision=precision, trim=True)
            writer.writerow([*(_csv_cell(props.get(c)) for c in columns), wkt])
        content = buffer.getvalue()
        mime, ext = "text/csv", "csv"
    return ExportOutput(
        format=req.format,
        mime_type=mime,
        filename=f"{req.filename}.{ext}",
        output_crs=req.output_crs,
        feature_count=len(geoms),
        content=_check_size(content),
        notes=notes,
    )


async def handle_render_map_fi(
    payload: RenderMapInput | dict,
) -> RenderMapOutput | ToolErrorResponse:
    req = parse_input(RenderMapInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        return render_map(req)
    except FiGeoError as exc:
        return exc.to_response()


async def handle_export_fi(payload: ExportInput | dict) -> ExportOutput | ToolErrorResponse:
    req = parse_input(ExportInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        return export(req)
    except FiGeoError as exc:
        return exc.to_response()
