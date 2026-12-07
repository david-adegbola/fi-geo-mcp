"""FastMCP server entrypoint for fi-geo-mcp (stdio and stateless streamable-http)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass

import httpx
from mcp.server.fastmcp import Context, FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations

from fi_geo_mcp.clients.base import build_async_http_client
from fi_geo_mcp.clients.metsakeskus import MetsakeskusClient
from fi_geo_mcp.clients.nls import NLSClient
from fi_geo_mcp.clients.syke import SykeClient
from fi_geo_mcp.config import Settings, configure_logging
from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.resources import (
    CRS_REFERENCE_URI,
    SOURCES_URI,
    render_crs_reference_json,
    render_sources_json,
)
from fi_geo_mcp.schemas.common import BBoxInput, SupportedCRS
from fi_geo_mcp.schemas.crs import TransformCoordinatesOutput, TransformPointInput
from fi_geo_mcp.schemas.environment import QueryProtectedAreasOutput
from fi_geo_mcp.schemas.forestry import QueryForestStandsOutput
from fi_geo_mcp.schemas.geocoding import (
    GeocodePlaceOutput,
    GeocodeSource,
    ReverseGeocodeOutput,
    SupportedLang,
)
from fi_geo_mcp.schemas.geographic_names import QueryGeographicNamesOutput
from fi_geo_mcp.tools.crs import handle_transform_coordinates
from fi_geo_mcp.tools.environment import handle_query_protected_areas_fi
from fi_geo_mcp.tools.forestry import handle_query_forest_stands_fi
from fi_geo_mcp.tools.geocoding import handle_geocode_place_fi, handle_reverse_geocode_fi
from fi_geo_mcp.tools.geographic_names import handle_query_geographic_names_fi

SERVER_INSTRUCTIONS = (
    "fi-geo-mcp provides Finnish open spatial data and deterministic CRS utilities. "
    "Axis order is always (x=lon, y=lat) for EPSG:4326 and (x=easting, y=northing) for "
    "EPSG:3067 (ETRS-TM35FIN). Use transform_coordinates offline without an API key. "
    "For Finnish street addresses via NLS open geocoding, prefer "
    "sources=['interpolated-road-addresses']. Always preserve CC BY 4.0 data attribution "
    "for NLS (Maanmittauslaitos), Metsakeskus, and SYKE outputs."
)

_OFFLINE_READONLY_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=False,
)

_OPEN_WORLD_READONLY_ANNOTATIONS = ToolAnnotations(
    readOnlyHint=True,
    destructiveHint=False,
    idempotentHint=True,
    openWorldHint=True,
)


def _unwrap_or_raise[T](result: T | ToolErrorResponse) -> T:
    """Return typed output for structuredContent or raise ToolError (isError=True)."""
    if isinstance(result, ToolErrorResponse):
        raise ToolError(result.model_dump_json())
    return result


@dataclass
class AppContext:
    """Lifespan-scoped shared resources injected into MCP tool handlers."""

    settings: Settings
    http_client: httpx.AsyncClient
    nls_client: NLSClient
    metsakeskus_client: MetsakeskusClient
    syke_client: SykeClient


def create_server(settings: Settings | None = None) -> FastMCP:
    """Create and wire the FastMCP server with typed tools, annotations, resources, and prompts."""
    cfg = settings or Settings()
    logger = configure_logging(cfg)

    @asynccontextmanager
    async def lifespan(_server: FastMCP) -> AsyncIterator[AppContext]:
        logger.info("Starting fi-geo-mcp server (transport=%s)", cfg.mcp_transport)
        async with build_async_http_client(timeout_seconds=cfg.nls_timeout_seconds) as http_client:
            nls_client = NLSClient(settings=cfg, http_client=http_client)
            metsakeskus_client = MetsakeskusClient(settings=cfg, http_client=http_client)
            syke_client = SykeClient(settings=cfg, http_client=http_client)
            yield AppContext(
                settings=cfg,
                http_client=http_client,
                nls_client=nls_client,
                metsakeskus_client=metsakeskus_client,
                syke_client=syke_client,
            )
        logger.info("Stopped fi-geo-mcp server")

    mcp = FastMCP(
        name="fi-geo-mcp",
        instructions=SERVER_INSTRUCTIONS,
        website_url="https://fi-geo-mcp.github.io/",
        host=cfg.mcp_host,
        port=cfg.mcp_port,
        stateless_http=True,
        json_response=True,
        lifespan=lifespan,
    )

    @mcp.tool(
        title="Transform Finnish Coordinates (EPSG:4326 <-> EPSG:3067)",
        annotations=_OFFLINE_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    def transform_coordinates(
        source_crs: SupportedCRS,
        target_crs: SupportedCRS,
        point: TransformPointInput | None = None,
        bbox: BBoxInput | None = None,
    ) -> TransformCoordinatesOutput:
        """Transform a single coordinate point or a bounding box between WGS84 (EPSG:4326)
        and Finland's national projected system ETRS-TM35FIN (EPSG:3067).
        Offline, deterministic, and does not require an NLS API key.
        Provide either 'point' or 'bbox' (not both).
        """
        payload = {
            "source_crs": source_crs,
            "target_crs": target_crs,
            "point": point.model_dump() if point is not None else None,
            "bbox": bbox.model_dump() if bbox is not None else None,
        }
        return _unwrap_or_raise(handle_transform_coordinates(payload))

    @mcp.tool(
        title="Geocode Finnish Place or Address (NLS)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    async def geocode_place_fi(
        query: str,
        ctx: Context,
        sources: list[GeocodeSource] | None = None,
        lang: SupportedLang = "fi",
        limit: int = 5,
    ) -> GeocodePlaceOutput:
        """Search Finnish place names, street addresses, or cadastral identifiers using
        the National Land Survey of Finland (NLS) Geocoding API v2. Returns normalized
        results with both WGS84 (EPSG:4326) and ETRS-TM35FIN (EPSG:3067) coordinates,
        municipality, source layer, and match confidence.
        """
        app_ctx: AppContext = ctx.request_context.lifespan_context
        result = await handle_geocode_place_fi(
            {"query": query, "sources": sources, "lang": lang, "limit": limit},
            client=app_ctx.nls_client,
            secret_value=app_ctx.settings.get_nls_api_key_value(),
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Reverse Geocode Finnish Coordinates (NLS)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    async def reverse_geocode_fi(
        x: float,
        y: float,
        ctx: Context,
        crs: SupportedCRS = "EPSG:4326",
        radius_km: float = 1.0,
        sources: list[GeocodeSource] | None = None,
        lang: SupportedLang = "fi",
        limit: int = 3,
    ) -> ReverseGeocodeOutput:
        """Look up the nearest Finnish address or named place for a given coordinate pair
        using the NLS Geocoding API v2. Accepts either WGS84 (EPSG:4326, x=lon, y=lat)
        or ETRS-TM35FIN (EPSG:3067, x=easting, y=northing) coordinates within Finland.
        """
        app_ctx: AppContext = ctx.request_context.lifespan_context
        result = await handle_reverse_geocode_fi(
            {
                "x": x,
                "y": y,
                "crs": crs,
                "radius_km": radius_km,
                "sources": sources,
                "lang": lang,
                "limit": limit,
            },
            client=app_ctx.nls_client,
            secret_value=app_ctx.settings.get_nls_api_key_value(),
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Query NLS Geographic Names Register",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    async def query_geographic_names_fi(
        ctx: Context,
        name: str | None = None,
        bbox: BBoxInput | None = None,
        place_type: str | None = None,
        limit: int = 10,
        include_geojson: bool = False,
    ) -> QueryGeographicNamesOutput:
        """Query the National Land Survey of Finland (NLS) Geographic Names Register
        (Nimistorekisteri, ~800,000 named places) via OGC API - Features v1. Filter by
        exact spelling, bounding box (WGS84 or ETRS-TM35FIN), and/or NLS placeType code.
        Returns concise, agent-friendly summaries capped to prevent context-window bloat.
        """
        app_ctx: AppContext = ctx.request_context.lifespan_context
        result = await handle_query_geographic_names_fi(
            {
                "name": name,
                "bbox": bbox.model_dump() if bbox is not None else None,
                "place_type": place_type,
                "limit": limit,
                "include_geojson": include_geojson,
            },
            client=app_ctx.nls_client,
            secret_value=app_ctx.settings.get_nls_api_key_value(),
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Query Finnish Forest Stands (Metsakeskus)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    async def query_forest_stands_fi(
        bbox: BBoxInput,
        ctx: Context,
        limit: int = 10,
    ) -> QueryForestStandsOutput:
        """Query open Finnish forest stand data from the Finnish Forest Centre (Metsakeskus)
        WFS 2.0.0 API within a Finland bounding box (EPSG:4326 or EPSG:3067). Does not
        require an API key. Returns concise stand summaries (area, species, fertility,
        development class, age, height, timber volume, and dual-CRS centroid).
        """
        app_ctx: AppContext = ctx.request_context.lifespan_context
        result = await handle_query_forest_stands_fi(
            {"bbox": bbox.model_dump(), "limit": limit},
            client=app_ctx.metsakeskus_client,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Query Finnish Protected Areas & Natura 2000 (SYKE)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    async def query_protected_areas_fi(
        bbox: BBoxInput,
        ctx: Context,
        limit: int = 10,
    ) -> QueryProtectedAreasOutput:
        """Query open Finnish Natura 2000 and nature conservation protected sites from the
        Finnish Environment Institute (SYKE) INSPIRE WFS 2.0.0 API within a Finland
        bounding box (EPSG:4326 or EPSG:3067). Does not require an API key.
        """
        app_ctx: AppContext = ctx.request_context.lifespan_context
        result = await handle_query_protected_areas_fi(
            {"bbox": bbox.model_dump(), "limit": limit},
            client=app_ctx.syke_client,
        )
        return _unwrap_or_raise(result)

    @mcp.resource(
        CRS_REFERENCE_URI,
        title="Finnish CRS Reference (EPSG:3067 & EPSG:4326)",
        mime_type="application/json",
    )
    def crs_reference_resource() -> str:
        """Reference guide for Finnish Coordinate Reference Systems (EPSG:3067, EPSG:4326)."""
        return render_crs_reference_json()

    @mcp.resource(
        SOURCES_URI,
        title="Finnish Open Spatial Data Sources & CC BY 4.0 Licenses",
        mime_type="application/json",
    )
    def sources_resource() -> str:
        """Catalog of supported Finnish open spatial data APIs and CC BY 4.0 licenses."""
        return render_sources_json()

    @mcp.prompt(
        title="Finnish Site Spatial Brief",
        description=(
            "Generate a structured spatial brief (dual CRS, nearby places, forest stands, "
            "and Natura 2000 protected areas) for a Finnish location."
        ),
    )
    def site_spatial_brief_fi(location: str, radius_km: float = 1.0) -> str:
        """Build a step-by-step agent prompt for analyzing any location in Finland."""
        return (
            f"Create a concise spatial brief for '{location}' in Finland "
            f"(search radius ~{radius_km} km):\n"
            "1. Locate the site using geocode_place_fi (or reverse_geocode_fi if coordinates "
            "were supplied) and report both WGS84 (EPSG:4326) and ETRS-TM35FIN (EPSG:3067) "
            "coordinates.\n"
            "2. Construct a small ETRS-TM35FIN bounding box around the site and check:\n"
            "   - Nearby official place names via query_geographic_names_fi\n"
            "   - Forest stand characteristics via query_forest_stands_fi (Metsakeskus)\n"
            "   - Overlapping or nearby Natura 2000 / protected sites via "
            "query_protected_areas_fi (SYKE)\n"
            "3. Present a structured summary and include mandatory CC BY 4.0 attribution for "
            "each data provider used."
        )

    return mcp


def main() -> None:
    """CLI entrypoint supporting stdio (default) and stateless streamable-http transports."""
    settings = Settings()
    server = create_server(settings)
    server.run(transport=settings.mcp_transport)


if __name__ == "__main__":
    main()
