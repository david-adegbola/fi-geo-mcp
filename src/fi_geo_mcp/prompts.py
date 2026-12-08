"""Task prompts (shown as slash commands in MCP clients) that chain fi-geo-mcp tools."""

from __future__ import annotations

_LOCATE = (
    "1. Locate '{location}'. If it is coordinates, use them (WGS84 is x=longitude, "
    "y=latitude). Otherwise call geocode_place_fi, which needs the user's NLS API key; if "
    "that fails with MISSING_API_KEY, ask the user for coordinates (or a point on a map) "
    "instead of guessing.\n"
)
_KEY_NOTE = (
    "If a step fails because a key is missing or a source is down, say which step and why, "
    "then carry on with the others. Read each result's result_status and limitations: "
    "report not_mapped and partial as unknown and truncated as incomplete, never as "
    "absence, and pass on the limitations that matter for the answer.\n"
)
_ATTRIBUTION = (
    "End with a 'Sources' list that reproduces the attribution string of every tool result "
    "you used."
)


def _radius(radius_m: float) -> int:
    """Clamp a radius to the 1-5000 m range the area tools accept."""
    return int(min(max(radius_m, 1), 5000))


def site_spatial_brief(location: str, radius_km: float) -> str:
    return (
        f"Create a concise spatial brief for '{location}' in Finland "
        f"(search radius ~{radius_km} km):\n"
        "1. Locate the site using geocode_place_fi (or reverse_geocode_fi if coordinates "
        "were supplied) and report both WGS84 (EPSG:4326) and ETRS-TM35FIN (EPSG:3067) "
        "coordinates.\n"
        "2. Using around={x, y, radius_m} with the site point and the radius above "
        "(radius_km * 1000, at most 5000 m), check:\n"
        "   - Protected areas, key habitats, heritage, groundwater, flood zones and "
        "watercourses in one call via get_site_constraints_fi\n"
        "   - Soil and peat via query_soil_fi\n"
        "   - Forest: query_forest_stands_fi (Metsakeskus stands) and, where there are no "
        "stands, get_forest_inventory_fi (Luke satellite estimates)\n"
        "   - Terrain (elevation, slope, aspect) via get_terrain_fi and the property via "
        "lookup_property_fi, if the user has an NLS API key\n"
        "   - Nearby official place names via query_geographic_names_fi\n"
        "3. If a step fails because a key is missing or a source is down, say so and "
        "continue with the others.\n"
        "4. Present a structured summary and reproduce the attribution string of each "
        "data provider used."
    )


def plot_screening(location: str, radius_m: float) -> str:
    r = _radius(radius_m)
    return (
        f"Screen the plot at '{location}' in Finland for building or land use, within "
        f"{r} m.\n"
        + _LOCATE.format(location=location)
        + f"2. Call get_site_constraints_fi with around={{x, y, radius_m: {r}}}. Report each "
        "flag (protected area, key habitat, heritage site, groundwater area, 1/100-year "
        "flood zone, watercourse) as yes, no or unknown, naming the sites found.\n"
        f"3. Call query_soil_fi with the same around. Say whether there is peat or clay and "
        "what that means for foundations and drainage; 'unmapped' usually means built-up "
        "land.\n"
        "4. With an NLS API key: get_terrain_fi at the point (elevation, slope, aspect) and "
        "lookup_property_fi by point (property ID, parcel area). Without a key, say these "
        "were skipped.\n"
        "5. Give a short verdict: a table of findings, then the items that need a closer "
        "look before any decision. This is a desk screening, not a permit decision; say so.\n"
        + _KEY_NOTE
        + _ATTRIBUTION
    )


def forest_check(location: str, radius_m: float) -> str:
    r = _radius(radius_m)
    return (
        f"Describe the forest at '{location}' in Finland, within {r} m.\n"
        + _LOCATE.format(location=location)
        + f"2. Call query_forest_stands_fi with around={{x, y, radius_m: {r}}}: list stands "
        "with main species, development class, age, height and volume per hectare.\n"
        "3. Call get_forest_inventory_fi at the point (window_pixels 5) for the Luke "
        "satellite estimate; use it to fill gaps where there are no stands, and note that it "
        "is a model estimate, not a field measurement.\n"
        f"4. Call query_key_habitats_fi and query_harvest_notices_fi with the same around: "
        "report habitats with cutting restrictions and any recent or planned fellings.\n"
        f"5. Call query_protected_areas_fi with the same around.\n"
        "6. Summarise: what grows here, how old and how much, what limits management, and "
        "what has recently been cut. Use a table for the stands.\n" + _KEY_NOTE + _ATTRIBUTION
    )


def flood_soil_check(location: str, radius_m: float) -> str:
    r = _radius(radius_m)
    return (
        f"Check water and ground conditions at '{location}' in Finland, within {r} m.\n"
        + _LOCATE.format(location=location)
        + f"2. Call query_groundwater_flood_fi with around={{x, y, radius_m: {r}}}: report "
        "groundwater areas and river or sea flood zones by return period (1/20, 1/100, "
        "1/1000 years).\n"
        f"3. Call query_soil_fi with the same around: soil types, peat, clay.\n"
        "4. With an NLS API key, call get_terrain_fi at the point for elevation and slope, "
        "and relate the elevation to any sea flood zone.\n"
        "5. Call get_ground_conditions_fi at the point for current snow depth and recent "
        "weather.\n"
        "6. Summarise the flood exposure, groundwater protection and ground conditions in "
        "plain language, with the numbers behind each statement.\n" + _KEY_NOTE + _ATTRIBUTION
    )


def property_map(property_id: str) -> str:
    return (
        f"Map Finnish property {property_id} and what lies on it.\n"
        f"1. Call lookup_property_fi with property_id='{property_id}' and "
        "include_geometry=true. It needs the user's NLS API key; if it fails with "
        "MISSING_API_KEY, explain how to get a free key at "
        "https://omatili.maanmittauslaitos.fi/ and stop.\n"
        "2. Report the parcels, total area and register date.\n"
        "3. Call get_site_constraints_fi with a bbox around the parcels (in EPSG:3067, from "
        "the parcel geometry) and query_soil_fi with the same bbox.\n"
        "4. Call render_map_fi with the parcel polygons plus any constraint sites found, "
        "labelled, with the attributions of the sources used. Show the SVG.\n"
        "5. Offer export_fi for the parcel geometry (GeoJSON or CSV).\n"
        "The register holds no owner data; do not speculate about owners.\n"
        + _KEY_NOTE
        + _ATTRIBUTION
    )
