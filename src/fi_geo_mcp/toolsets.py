"""Named groups of tools, so a client can load only what a task needs.

`core` (place search, coordinates, catalogue) is always on. Choose the rest with the
`FI_GEO_TOOLSETS` environment variable (server-wide) or, over streamable HTTP, the
`?toolsets=` query parameter on the MCP URL (per connection), e.g. `forest,environment`.
"""

from __future__ import annotations

TOOLSETS: dict[str, tuple[str, ...]] = {
    "core": (
        "geocode_place_fi",
        "reverse_geocode_fi",
        "query_geographic_names_fi",
        "transform_coordinates",
        "get_crs_reference_fi",
        "get_data_sources_fi",
        "search_datasets_fi",
    ),
    "forest": (
        "query_forest_stands_fi",
        "query_harvest_notices_fi",
        "query_key_habitats_fi",
        "get_forest_inventory_fi",
        "get_vegetation_index_fi",
    ),
    "environment": (
        "get_site_constraints_fi",
        "query_protected_areas_fi",
        "query_heritage_sites_fi",
        "query_soil_fi",
        "query_groundwater_flood_fi",
        "get_ground_conditions_fi",
    ),
    "property": (
        "lookup_property_fi",
        "get_terrain_fi",
    ),
    "analysis": (
        "run_geo_operation_fi",
        "render_map_fi",
        "export_fi",
    ),
}

TOOLSET_DESCRIPTIONS: dict[str, str] = {
    "core": "Place search, coordinate transforms, CRS reference, source list, dataset search.",
    "forest": "Forest stands, harvest notices, key habitats, MS-NFI inventory, vegetation index.",
    "environment": "Site constraints, protected areas, heritage, soil, flood and groundwater, "
    "weather and ground conditions.",
    "property": "Cadastral parcels and terrain (NLS key needed).",
    "analysis": "Offline geometry operations, SVG maps and GeoJSON/CSV/KML export.",
}


def parse_toolsets(value: str | None, *, strict: bool) -> frozenset[str] | None:
    """Return the enabled tool names, or None for all tools.

    `value` is a comma-separated list of toolset names; empty or `all` means every tool.
    With `strict`, unknown names raise ValueError (startup config); otherwise they are ignored
    (a URL parameter should not break a connection).
    """
    if value is None:
        return None
    names = {part.strip().lower() for part in value.split(",") if part.strip()}
    if not names or "all" in names:
        return None
    unknown = names - TOOLSETS.keys()
    if unknown and strict:
        raise ValueError(
            f"Unknown toolset(s): {', '.join(sorted(unknown))}. "
            f"Choose from: {', '.join(TOOLSETS)} (or 'all')."
        )
    enabled = {"core"} | (names & TOOLSETS.keys())
    return frozenset(tool for name in enabled for tool in TOOLSETS[name])
