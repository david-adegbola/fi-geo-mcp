"""Shared helpers for bbox-filtered OGC WFS 2.0.0 GeoJSON queries and property parsing."""

from __future__ import annotations

from typing import Any

from fi_geo_mcp.area import CIRCLE_CANDIDATES, BBoxTM35FIN, SearchArea
from fi_geo_mcp.clients.base import BaseSpatialClient
from fi_geo_mcp.errors import UpstreamParseError

# Stored on a feature dict by fetch_wfs_features; not a GeoJSON member.
DISTANCE_KEY = "_fi_geo_distance_m"


async def fetch_wfs_features(
    client: BaseSpatialClient,
    *,
    path: str,
    layer: str,
    bbox_tm35fin: BBoxTM35FIN | None = None,
    limit: int,
    operation: str,
    area: SearchArea | None = None,
    extra_params: dict[str, Any] | None = None,
    cql_filter: str | None = None,
    geometry_column: str = "GEOMETRY",
    bbox_param: str | None = None,
    output_format: str = "application/json",
    srs_name: str | None = "EPSG:3067",
    send_count: bool = True,
    keep_order: bool = False,
) -> tuple[list[dict[str, Any]], bool]:
    """Fetch at most `limit` GeoJSON features (EPSG:3067) in a TM35FIN bbox or search area.

    Requests one extra feature so truncation is detectable even when the server does not
    report `numberMatched`. Returns (features, truncated). With `cql_filter` (GeoServer), the
    bbox is expressed as a CQL BBOX on `geometry_column` because GeoServer rejects `bbox` and
    `CQL_FILTER` together. Servers that only filter in another CRS (e.g. ArcGIS WFS, which
    returns EPSG:4326) take a pre-formatted `bbox_param` instead of `bbox_tm35fin`, with
    `srs_name=None` and their own `output_format`. `send_count=False` omits the `count`
    parameter (for servers that fail on it) and cuts the result to `limit` locally.

    With a circular `area`, a CQL query filters on the server with DWITHIN; otherwise up to
    CIRCLE_CANDIDATES features of the envelope are fetched and those outside the circle are
    dropped here, nearest first unless `keep_order`. Each feature that has a geometry gets
    its distance from the centre under DISTANCE_KEY.
    """
    if area is not None:
        bbox_tm35fin = area.bbox
    circle = area if area is not None and area.is_circle else None
    client_filter = circle is not None and cql_filter is None and bbox_param is None
    fetch_limit = max(limit, CIRCLE_CANDIDATES) if client_filter else limit

    params: dict[str, Any] = {
        "service": "WFS",
        "version": "2.0.0",
        "request": "GetFeature",
        "typeNames": layer,
        "outputFormat": output_format,
    }
    if send_count:
        params["count"] = fetch_limit + 1
    if srs_name:
        params["srsName"] = srs_name
    if bbox_param is not None:
        params["bbox"] = bbox_param
    elif bbox_tm35fin is not None:
        min_e, min_n, max_e, max_n = bbox_tm35fin
        bbox_values = f"{min_e:.3f},{min_n:.3f},{max_e:.3f},{max_n:.3f}"
        if cql_filter:
            if circle is not None and circle.centre is not None:
                east, north = circle.centre
                spatial = (
                    f"DWITHIN({geometry_column},POINT({east:.3f} {north:.3f}),"
                    f"{circle.radius_m:.3f},meters)"
                )
            else:
                spatial = f"BBOX({geometry_column},{bbox_values},'EPSG:3067')"
            params["CQL_FILTER"] = f"({cql_filter}) AND {spatial}"
        else:
            params["bbox"] = f"{bbox_values},EPSG:3067"
    else:
        raise ValueError("fetch_wfs_features needs bbox_tm35fin, area or bbox_param")
    if extra_params:
        params.update(extra_params)
    payload = await client._get_json(path, params=params, operation=operation)  # noqa: SLF001
    raw_features = payload.get("features")
    if not isinstance(raw_features, list):
        raise UpstreamParseError(
            f"WFS response for {layer} is missing a valid 'features' list.",
            details={"operation": operation},
        )
    features = [f for f in raw_features if isinstance(f, dict)]
    number_matched = payload.get("numberMatched", payload.get("totalFeatures"))
    server_truncated = len(features) > fetch_limit or (
        isinstance(number_matched, int) and number_matched > min(len(features), fetch_limit)
    )
    features = features[:fetch_limit]

    if circle is not None:
        located = [(f, *circle.locate(f.get("geometry"))) for f in features]
        for feature, _, distance in located:
            feature[DISTANCE_KEY] = distance
        if client_filter:
            located = [entry for entry in located if entry[1]]
            if not keep_order:
                located.sort(key=lambda entry: entry[2] if entry[2] is not None else 0.0)
            features = [feature for feature, _, _ in located]
            # Features beyond the candidates may lie in the circle too: report truncation.
            return features[:limit], len(features) > limit or server_truncated
    return features[:limit], server_truncated


def feature_distance(feature: dict[str, Any]) -> float | None:
    """The distance from the search centre that fetch_wfs_features stored, if any."""
    value = feature.get(DISTANCE_KEY)
    return value if isinstance(value, float) else None


def feature_props(feature: dict[str, Any]) -> dict[str, Any]:
    """A GeoJSON feature's properties, or {} when missing or malformed."""
    raw = feature.get("properties")
    return raw if isinstance(raw, dict) else {}


def lower_props(feature: dict[str, Any]) -> dict[str, Any]:
    """Return a feature's properties with lower-cased keys (WFS servers vary in casing)."""
    return {str(k).lower(): v for k, v in feature_props(feature).items()}


def prop_str(props: dict[str, Any], *keys: str) -> str | None:
    """First non-blank property among `keys` (lower-case), stripped, as a string."""
    for key in keys:
        val = props.get(key)
        if val is not None and str(val).strip():
            return str(val).strip()
    return None


def prop_float(props: dict[str, Any], *keys: str, ndigits: int = 2) -> float | None:
    """First numeric property among `keys` (lower-case), rounded."""
    for key in keys:
        val = props.get(key)
        if isinstance(val, (int, float)) and not isinstance(val, bool):
            return round(float(val), ndigits)
    return None


def prop_date(props: dict[str, Any], *keys: str) -> str | None:
    """First ISO date/datetime property among `keys`, reduced to YYYY-MM-DD."""
    value = prop_str(props, *keys)
    return value[:10] if value and len(value) >= 10 and value[4] == "-" else value
