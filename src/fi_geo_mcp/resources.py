"""Read-only MCP Resources for Finnish CRS reference and open data source attribution."""

from __future__ import annotations

import json
from typing import Any

from fi_geo_mcp import __version__
from fi_geo_mcp.catalogue import DATASET_REFERENCE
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
                "type": "projected (reference only)",
                "units": "meters",
                "axes": ["easting (E)", "northing (N)"],
                "usage": "Finnish 1-degree municipal Gauss-Kruger engineering zones.",
            },
        ],
    }


def get_sources_data() -> dict[str, Any]:
    """Return data sources with endpoints, licences and reference facts (see catalogue.py)."""
    data = _sources_base()
    for source in data["sources"]:
        source["reference"] = DATASET_REFERENCE[source["id"]]
    return data


def _sources_base() -> dict[str, Any]:
    return {
        "schema_version": "1.1",
        "server_version": __version__,
        "software_license": "MIT",
        "sources": [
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
            {
                "id": "metsakeskus_forest_stands_wfs",
                "name": "Metsakeskus Open Forest Stands WFS v1",
                "provider": "Finnish Forest Centre (Suomen metsakeskus)",
                "base_url": "https://avoin.metsakeskus.fi/rajapinnat/v1/stand/ows",
                "requires_api_key": False,
                "license": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "attribution": (
                    "Contains open forest resource data from the Finnish Forest Centre "
                    "(Suomen metsakeskus), CC BY 4.0."
                ),
                "tools": ["query_forest_stands_fi"],
            },
            {
                "id": "metsakeskus_forest_use_declarations_wfs",
                "name": "Metsakeskus Open Forest-Use Declarations WFS v1",
                "provider": "Finnish Forest Centre (Suomen metsakeskus)",
                "base_url": "https://avoin.metsakeskus.fi/rajapinnat/v1/forestusedeclaration/ows",
                "requires_api_key": False,
                "license": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "attribution": (
                    "Contains open forest resource data from the Finnish Forest Centre "
                    "(Suomen metsakeskus), CC BY 4.0."
                ),
                "tools": ["query_harvest_notices_fi"],
            },
            {
                "id": "metsakeskus_habitats_wfs",
                "name": "Metsakeskus Open Valuable Forest Habitats WFS v1",
                "provider": "Finnish Forest Centre (Suomen metsakeskus)",
                "base_url": "https://avoin.metsakeskus.fi/rajapinnat/v1/habitat/ows",
                "requires_api_key": False,
                "license": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "attribution": (
                    "Contains open forest resource data from the Finnish Forest Centre "
                    "(Suomen metsakeskus), CC BY 4.0."
                ),
                "tools": ["query_key_habitats_fi", "get_site_constraints_fi"],
            },
            {
                "id": "museovirasto_protected_sites_wfs",
                "name": "Museovirasto Protected Cultural Heritage WFS (rajapinta_suojellut)",
                "provider": "Finnish Heritage Agency (Museovirasto)",
                "base_url": "https://geoserver.museovirasto.fi/geoserver/rajapinta_suojellut/wfs",
                "requires_api_key": False,
                "license": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "attribution": (
                    "Contains data from the Finnish Heritage Agency (Museovirasto) cultural "
                    "environment register, CC BY 4.0."
                ),
                "tools": ["query_heritage_sites_fi", "get_site_constraints_fi"],
            },
            {
                "id": "fmi_open_data_wfs",
                "name": "FMI Open Data WFS (daily observations, HARMONIE point forecast)",
                "provider": "Finnish Meteorological Institute (Ilmatieteen laitos)",
                "base_url": "https://opendata.fmi.fi/wfs",
                "requires_api_key": False,
                "license": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "attribution": (
                    "Contains open data from the Finnish Meteorological Institute "
                    "(Ilmatieteen laitos), CC BY 4.0."
                ),
                "tools": ["get_ground_conditions_fi"],
            },
            {
                "id": "avoindata_ckan",
                "name": "avoindata.suomi.fi CKAN API (package_search)",
                "provider": "Digital and Population Data Services Agency (avoindata.suomi.fi)",
                "base_url": "https://avoindata.suomi.fi/data/api/3/action/package_search",
                "requires_api_key": False,
                "license": "CC BY 4.0 (catalogue metadata); each dataset's own license applies",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "attribution": (
                    "Dataset metadata from the Finnish open data portal avoindata.suomi.fi "
                    "(CC BY 4.0). "
                    "Each dataset's own license applies to its data."
                ),
                "tools": ["search_datasets_fi"],
            },
            {
                "id": "gtk_maapera_wfs",
                "name": "GTK Superficial Deposits (Maaperä) ArcGIS REST",
                "provider": "Geological Survey of Finland (GTK)",
                "base_url": (
                    "https://gtkdata.gtk.fi/arcgis/rest/services/Rajapinnat/GTK_Maapera_WFS/"
                    "MapServer"
                ),
                "requires_api_key": False,
                "license": "CC BY 4.0",
                "license_url": "https://www.gtk.fi/en/open-licence/",
                "attribution": (
                    "Contains data from the Geological Survey of Finland (GTK) superficial "
                    "deposits map (Maaperä), CC BY 4.0."
                ),
                "tools": ["query_soil_fi"],
            },
            {
                "id": "nls_cadastral_parcels_v3",
                "name": "NLS Cadastral Register open parcels (kiinteisto-avoin OGC API - Features)",
                "provider": "National Land Survey of Finland (Maanmittauslaitos)",
                "base_url": (
                    "https://avoin-paikkatieto.maanmittauslaitos.fi/kiinteisto-avoin/"
                    "simple-features/v3/"
                ),
                "collection": "PalstanSijaintitiedot",
                "requires_api_key": True,
                "env_var": "NLS_API_KEY",
                "auth_method": "HTTP Basic Auth (username=NLS_API_KEY, empty password)",
                "license": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "attribution": (
                    "Contains data from the National Land Survey of Finland "
                    "(Maanmittauslaitos) Cadastral Register, CC BY 4.0."
                ),
                "tools": ["lookup_property_fi"],
            },
            {
                "id": "nls_elevation_model_2m_wcs",
                "name": "NLS Elevation model 2 m, WCS 2.0.1 (korkeusmalli_2m)",
                "provider": "National Land Survey of Finland (Maanmittauslaitos)",
                "base_url": (
                    "https://avoin-karttakuva.maanmittauslaitos.fi/ortokuvat-ja-korkeusmallit/"
                    "wcs/v2"
                ),
                "collection": "korkeusmalli_2m",
                "requires_api_key": True,
                "env_var": "NLS_API_KEY",
                "auth_method": "HTTP Basic Auth (username=NLS_API_KEY, empty password)",
                "license": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "attribution": (
                    "Contains data from the National Land Survey of Finland "
                    "(Maanmittauslaitos) Elevation model 2 m, CC BY 4.0."
                ),
                "tools": ["get_terrain_fi"],
            },
            {
                "id": "luke_mvmi_2023_geotiff",
                "name": "Luke Multi-source National Forest Inventory 2023 raster maps (MS-NFI)",
                "provider": "Natural Resources Institute Finland (Luke)",
                "base_url": "https://www.nic.funet.fi/index/geodata/luke/vmi/2023/",
                "requires_api_key": False,
                "license": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "attribution": (
                    "©Natural Resources Institute Finland, 2023. The Multi-source National "
                    "Forest Inventory Raster Maps of 2023 (MS-NFI), CC BY 4.0."
                ),
                "tools": ["get_forest_inventory_fi"],
            },
            {
                "id": "copernicus_statistical_api",
                "name": "Copernicus Data Space Sentinel Hub Statistical API (Sentinel-2 L2A)",
                "provider": "European Union Copernicus Data Space Ecosystem",
                "base_url": "https://sh.dataspace.copernicus.eu/api/v1/statistics",
                "requires_api_key": True,
                "license": "Copernicus Sentinel data terms (free, full and open; attribution)",
                "license_url": (
                    "https://sentinels.copernicus.eu/documents/247904/690755/"
                    "Sentinel_Data_Legal_Notice"
                ),
                "attribution": (
                    "Contains modified Copernicus Sentinel data, processed by the Copernicus "
                    "Data Space Ecosystem."
                ),
                "tools": ["get_vegetation_index_fi"],
            },
            {
                "id": "syke_protected_sites_wfs",
                "name": "SYKE INSPIRE Protected Sites / Natura 2000 WFS",
                "provider": "Finnish Environment Institute (SYKE)",
                "base_url": "https://paikkatiedot.ymparisto.fi/geoserver/inspire_ps/wfs",
                "requires_api_key": False,
                "license": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "attribution": (
                    "Contains open environmental data from the Finnish Environment Institute "
                    "(SYKE), CC BY 4.0."
                ),
                "tools": ["query_protected_areas_fi", "get_site_constraints_fi"],
            },
            {
                "id": "syke_groundwater_flood_wfs",
                "name": "SYKE INSPIRE Groundwater (GE), Flood Hazard (NZ) and Hydrography (HY) WFS",
                "provider": "Finnish Environment Institute (SYKE)",
                "base_url": "https://paikkatiedot.ymparisto.fi/geoserver/",
                "requires_api_key": False,
                "license": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "attribution": (
                    "Contains open environmental data from the Finnish Environment Institute "
                    "(SYKE), CC BY 4.0."
                ),
                "tools": ["query_groundwater_flood_fi", "get_site_constraints_fi"],
            },
        ],
    }


def render_crs_reference_json() -> str:
    return json.dumps(get_crs_reference_data(), indent=2, ensure_ascii=False)


def render_sources_json() -> str:
    return json.dumps(get_sources_data(), indent=2, ensure_ascii=False)
