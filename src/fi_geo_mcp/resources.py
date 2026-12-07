"""Read-only MCP Resources for Finnish CRS reference and open data source attribution."""

from __future__ import annotations

import json
from typing import Any

from fi_geo_mcp import __version__
from fi_geo_mcp.crs import FINLAND_TM35FIN_BOUNDS, FINLAND_WGS84_BOUNDS

CRS_REFERENCE_URI = "fi-geo://crs/reference"
SOURCES_URI = "fi-geo://sources"


def get_crs_reference_data() -> dict[str, Any]:
    """Return offline reference metadata for Finnish Coordinate Reference Systems."""
    return {
        "schema_version": "1.0",
        "server_version": __version__,
        "axis_order_convention": (
            "fi-geo-mcp uses pyproj(always_xy=True) everywhere: x=lon/easting, y=lat/northing."
        ),
        "coordinate_reference_systems": [
            {
                "code": "EPSG:3067",
                "name": "ETRS89 / TM35FIN (E,N)",
                "type": "projected",
                "units": "meters",
                "axes": ["easting (E)", "northing (N)"],
                "finland_bounds": {
                    "min_easting": FINLAND_TM35FIN_BOUNDS[0],
                    "min_northing": FINLAND_TM35FIN_BOUNDS[1],
                    "max_easting": FINLAND_TM35FIN_BOUNDS[2],
                    "max_northing": FINLAND_TM35FIN_BOUNDS[3],
                },
                "usage": (
                    "National standard projected CRS across NLS (Maanmittauslaitos), "
                    "Metsakeskus, and SYKE datasets."
                ),
            },
            {
                "code": "EPSG:4326",
                "ogc_alias": "OGC:CRS84",
                "name": "WGS 84",
                "type": "geographic",
                "units": "decimal degrees",
                "axes": ["longitude (lon)", "latitude (lat)"],
                "finland_bounds": {
                    "min_lon": FINLAND_WGS84_BOUNDS[0],
                    "min_lat": FINLAND_WGS84_BOUNDS[1],
                    "max_lon": FINLAND_WGS84_BOUNDS[2],
                    "max_lat": FINLAND_WGS84_BOUNDS[3],
                },
                "usage": "Global web maps, GeoJSON default, and AI agent default.",
            },
            {
                "code": "EPSG:3873..EPSG:3885",
                "name": "ETRS-GK19FIN .. ETRS-GK31FIN",
                "type": "projected (reference only, planned v2)",
                "units": "meters",
                "axes": ["easting (E)", "northing (N)"],
                "usage": "Finnish 1-degree municipal Gauss-Kruger engineering zones.",
            },
        ],
    }


def get_sources_data() -> dict[str, Any]:
    """Return supported open spatial data sources, endpoints, and CC BY 4.0 licenses."""
    return {
        "schema_version": "1.0",
        "server_version": __version__,
        "software_license": "MIT",
        "active_sources_v1": [
            {
                "id": "nls_geocoding_v2",
                "name": "NLS Geocoding API v2 (Pelias)",
                "provider": "National Land Survey of Finland (Maanmittauslaitos)",
                "base_url": "https://avoin-paikkatieto.maanmittauslaitos.fi/geocoding/v2/pelias/",
                "requires_api_key": True,
                "env_var": "NLS_API_KEY",
                "auth_method": "HTTP Basic Auth (username=NLS_API_KEY, empty password)",
                "license": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "attribution": (
                    "Contains data from the National Land Survey of Finland "
                    "(Maanmittauslaitos), CC BY 4.0."
                ),
                "tools": ["geocode_place_fi", "reverse_geocode_fi"],
            },
            {
                "id": "nls_geographic_names_v1",
                "name": "NLS Geographic Names OGC API - Features v1 (Nimistorekisteri)",
                "provider": "National Land Survey of Finland (Maanmittauslaitos)",
                "base_url": "https://avoin-paikkatieto.maanmittauslaitos.fi/geographic-names/features/v1/",
                "collection": "places",
                "requires_api_key": True,
                "env_var": "NLS_API_KEY",
                "auth_method": "HTTP Basic Auth (username=NLS_API_KEY, empty password)",
                "license": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "attribution": (
                    "Contains data from the National Land Survey of Finland "
                    "(Maanmittauslaitos) Geographic Names Register, CC BY 4.0."
                ),
                "tools": ["query_geographic_names_fi"],
            },
        ],
        "planned_sources_v2": [
            {
                "id": "metsakeskus_forest_data",
                "provider": "Finnish Forest Centre (Suomen metsakeskus)",
                "license": "CC BY 4.0",
                "datasets": ["stand", "gridcell", "specialfeature"],
            },
            {
                "id": "syke_environmental_data",
                "provider": "Finnish Environment Institute (SYKE)",
                "license": "CC BY 4.0",
                "datasets": ["natura2000", "protected_areas", "watersheds"],
            },
        ],
    }


def render_crs_reference_json() -> str:
    return json.dumps(get_crs_reference_data(), indent=2, ensure_ascii=False)


def render_sources_json() -> str:
    return json.dumps(get_sources_data(), indent=2, ensure_ascii=False)
