"""Handler for get_site_constraints_fi MCP tool (one call over several constraint layers)."""

from __future__ import annotations

from collections.abc import Awaitable
from typing import Any

from fi_geo_mcp.clients.metsakeskus import MetsakeskusClient
from fi_geo_mcp.clients.museovirasto import MuseovirastoClient
from fi_geo_mcp.clients.syke import SykeClient
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.constraints import (
    GetSiteConstraintsInput,
    GetSiteConstraintsOutput,
    SiteConstraintFlags,
)
from fi_geo_mcp.tools._common import bbox_to_tm35fin, gather_layers, layer_warnings, parse_input

LIST_LAYERS = (
    "protected_areas",
    "key_habitats",
    "heritage_sites",
    "groundwater_areas",
    "watercourses",
)


async def handle_get_site_constraints_fi(
    payload: GetSiteConstraintsInput | dict,
    *,
    syke: SykeClient,
    metsakeskus: MetsakeskusClient,
    museovirasto: MuseovirastoClient,
) -> GetSiteConstraintsOutput | ToolErrorResponse:
    """Check protected areas, key habitats, heritage, groundwater, flood and watercourses."""
    req = parse_input(GetSiteConstraintsInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        min_e, min_n, max_e, max_n = bbox_to_tm35fin(req.bbox)
    except FiGeoError as exc:
        return exc.to_response()
    b = req.buffer_m
    bbox = (min_e - b, min_n - b, max_e + b, max_n + b)
    n = req.limit
    jobs: dict[str, Awaitable[Any]] = {
        "protected_areas": syke.query_protected_areas(bbox_tm35fin=bbox, limit=n),
        "key_habitats": metsakeskus.query_key_habitats(bbox_tm35fin=bbox, limit=n),
        "heritage_sites": museovirasto.query_heritage_sites(bbox_tm35fin=bbox, limit=n),
        "groundwater_areas": syke.water.groundwater_areas(bbox_tm35fin=bbox, limit=n),
        "watercourses": syke.water.watercourses(bbox_tm35fin=bbox, limit=n),
        "flood_river_1_100a": syke.water.flood_zone(
            bbox_tm35fin=bbox, flood_type="river", return_period=100
        ),
        "flood_sea_1_100a": syke.water.flood_zone(
            bbox_tm35fin=bbox, flood_type="sea", return_period=100
        ),
    }
    ok, failed = await gather_layers(jobs)
    warnings = layer_warnings(failed)
    if "heritage_sites" in ok:
        heritage_items, heritage_truncated, heritage_warnings = ok["heritage_sites"]
        ok["heritage_sites"] = (heritage_items, heritage_truncated)
        warnings.extend(heritage_warnings)
    if not ok:
        first = next(iter(failed.values()))
        return ToolErrorResponse(
            error=first.code, message="All constraint layers failed: " + "; ".join(warnings)
        )

    lists: dict[str, list[Any]] = {}
    truncated: dict[str, bool] = {}
    for name in LIST_LAYERS:
        items, layer_truncated = ok.get(name, ([], False))
        lists[name] = items
        if layer_truncated:
            truncated[name] = True

    def present(name: str) -> bool | None:
        return bool(lists[name]) if name in ok else None

    flood_names = ("flood_river_1_100a", "flood_sea_1_100a")
    zones = [ok[f] for f in flood_names if f in ok]
    flood_flag = (
        True
        if any(z.intersects for z in zones)
        else (False if len(zones) == len(flood_names) else None)
    )
    return GetSiteConstraintsOutput(
        searched_bbox_tm35fin=[round(v, 3) for v in bbox],
        buffer_m=b,
        flags=SiteConstraintFlags(
            protected_area=present("protected_areas"),
            key_habitat=present("key_habitats"),
            heritage_site=present("heritage_sites"),
            groundwater_area=present("groundwater_areas"),
            flood_zone_1_100a=flood_flag,
            watercourse=present("watercourses"),
        ),
        protected_areas=lists["protected_areas"],
        key_habitats=lists["key_habitats"],
        heritage_sites=lists["heritage_sites"],
        groundwater_areas=lists["groundwater_areas"],
        flood_zones_1_100a=zones,
        watercourses=lists["watercourses"],
        truncated=truncated,
        warnings=warnings,
    )
