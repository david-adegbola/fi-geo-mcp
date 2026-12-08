"""Handler for get_site_constraints_fi MCP tool (one call over several constraint layers)."""

from __future__ import annotations

from collections.abc import Awaitable
from typing import Any

from fi_geo_mcp.clients.metsakeskus import MetsakeskusClient
from fi_geo_mcp.clients.museovirasto import MuseovirastoClient, buffer_zone_note
from fi_geo_mcp.clients.syke import SykeClient
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.constraints import (
    GetSiteConstraintsInput,
    GetSiteConstraintsOutput,
    SiteConstraintFlags,
)
from fi_geo_mcp.tools._common import (
    Assessment,
    gather_layers,
    layer_warnings,
    parse_input,
    search_area,
)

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
        area = search_area(req).buffered(req.buffer_m)
    except FiGeoError as exc:
        return exc.to_response()
    n = req.limit
    jobs: dict[str, Awaitable[Any]] = {
        "protected_areas": syke.query_protected_areas(area=area, limit=n),
        "key_habitats": metsakeskus.query_key_habitats(area=area, limit=n),
        "heritage_sites": museovirasto.query_heritage_sites(area=area, limit=n),
        "groundwater_areas": syke.water.groundwater_areas(area=area, limit=n),
        "watercourses": syke.water.watercourses(area=area, limit=n),
        "flood_river_1_100a": syke.water.flood_zone(
            area=area, flood_type="river", return_period=100
        ),
        "flood_sea_1_100a": syke.water.flood_zone(area=area, flood_type="sea", return_period=100),
        "flood_mapped_river": syke.water.flood_mapped(area=area, flood_type="river"),
        "flood_mapped_sea": syke.water.flood_mapped(area=area, flood_type="sea"),
    }
    ok, failed = await gather_layers(jobs)
    warnings = layer_warnings(failed)
    if "heritage_sites" in ok:
        heritage = ok["heritage_sites"]
        ok["heritage_sites"] = (heritage.sites, heritage.truncated)
        warnings.extend(heritage.warnings)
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
    mapped_checks = [f"flood_mapped_{t}" for t in ("river", "sea")]
    flood_map_exists = any(ok.get(name) for name in mapped_checks)
    notes: list[str] = []
    flood_unmapped = False
    if any(z.intersects for z in zones):
        flood_flag: bool | None = True
    elif len(zones) == len(flood_names) and flood_map_exists:
        flood_flag = False
    else:
        flood_flag = None
        flood_unmapped = all(name in ok for name in mapped_checks) and not flood_map_exists
        if flood_unmapped:
            notes.append(
                "No flood hazard map covers this area, so flood_zone_1_100a is null: flood "
                "exposure here is unknown, not ruled out."
            )
    if truncated:
        notes.append(
            f"Layers with more items than the {n} listed per layer: "
            + ", ".join(truncated)
            + ". The flags are still right; the lists are not complete."
        )
    if buffer_note := buffer_zone_note(lists["heritage_sites"]):
        notes.append(buffer_note)
    flags = SiteConstraintFlags(
        protected_area=present("protected_areas"),
        key_habitat=present("key_habitats"),
        heritage_site=present("heritage_sites"),
        groundwater_area=present("groundwater_areas"),
        flood_zone_1_100a=flood_flag,
        watercourse=present("watercourses"),
    )
    found = sum(1 for value in flags.model_dump().values() if value)
    assessment = Assessment(
        area=area,
        found=found,
        truncated=bool(truncated),
        failed=warnings,
        # Nothing found, but flood is unknown here: not "none found".
        not_mapped=flood_unmapped and not found,
        notes=notes,
        none_found_note=(
            "None of the checked registers has a constraint here. They do not cover "
            "land-use plans or unregistered features, so this is not a full site survey."
        ),
    )
    return GetSiteConstraintsOutput(
        searched_bbox_tm35fin=[round(v, 3) for v in area.bbox],
        buffer_m=req.buffer_m,
        flags=flags,
        protected_areas=lists["protected_areas"],
        key_habitats=lists["key_habitats"],
        heritage_sites=lists["heritage_sites"],
        groundwater_areas=lists["groundwater_areas"],
        flood_zones_1_100a=zones,
        watercourses=lists["watercourses"],
        truncated=truncated,
        warnings=warnings,
        **assessment.fields(),
    )
