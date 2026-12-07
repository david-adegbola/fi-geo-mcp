"""FastMCP server entrypoint for fi-geo-mcp (stdio and streamable-http transports)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any

import httpx
from mcp.server.fastmcp import Context, FastMCP

from fi_geo_mcp.clients.base import build_async_http_client
from fi_geo_mcp.clients.metsakeskus import MetsakeskusClient
from fi_geo_mcp.clients.nls import NLSClient
from fi_geo_mcp.clients.syke import SykeClient
from fi_geo_mcp.config import Settings, configure_logging
from fi_geo_mcp.resources import (
    CRS_REFERENCE_URI,
    SOURCES_URI,
    render_crs_reference_json,
    render_sources_json,
)
from fi_geo_mcp.schemas.common import BBoxInput, SupportedCRS
from fi_geo_mcp.schemas.crs import TransformPointInput
from fi_geo_mcp.schemas.geocoding import GeocodeSource, SupportedLang
from fi_geo_mcp.tools.crs import handle_transform_coordinates
from fi_geo_mcp.tools.environment import handle_query_protected_areas_fi
from fi_geo_mcp.tools.forestry import handle_query_forest_stands_fi
from fi_geo_mcp.tools.geocoding import handle_geocode_place_fi, handle_reverse_geocode_fi
from fi_geo_mcp.tools.geographic_names import handle_query_geographic_names_fi


@dataclass
class AppContext:
    """Lifespan-scoped shared resources injected into MCP tool handlers."""

    settings: Settings
    http_client: httpx.AsyncClient
    nls_client: NLSClient
    metsakeskus_client: MetsakeskusClient
    syke_client: SykeClient


def create_server(settings: Settings | None = None) -> FastMCP:
    """Create and wire the FastMCP server with all v1 and v2 tools and resources."""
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
        host=cfg.mcp_host,
        port=cfg.mcp_port,
        lifespan=lifespan,
    )

    @mcp.tool()
    def transform_coordinates(
        source_crs: SupportedCRS,
        target_crs: SupportedCRS,
        point: TransformPointInput | None = None,
        bbox: BBoxInput | None = None,
    ) -> dict[str, Any]:
        """Transform a single coordinate point or a bounding box between WGS84 (EPSG:4326)
        and Finland's national projected system ETRS-TM35FIN (EPSG:3067).
        Offline, deterministic, and does not require an NLS API key.
        Provide either 'point' or 'bbox' (not both).
        """
        payload: dict[str, Any] = {
            "source_crs": source_crs,
            "target_crs": target_crs,
            "point": point.model_dump() if point is not None else None,
            "bbox": bbox.model_dump() if bbox is not None else None,
        }
        result = handle_transform_coordinates(payload)
        return result.model_dump()

    @mcp.tool()
    async def geocode_place_fi(
        query: str,
        ctx: Context,
        sources: list[GeocodeSource] | None = None,
        lang: SupportedLang = "fi",
        limit: int = 5,
    ) -> dict[str, Any]:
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
        return result.model_dump()

    @mcp.tool()
    async def reverse_geocode_fi(
        x: float,
        y: float,
        ctx: Context,
        crs: SupportedCRS = "EPSG:4326",
        radius_km: float = 1.0,
        sources: list[GeocodeSource] | None = None,
        lang: SupportedLang = "fi",
        limit: int = 3,
    ) -> dict[str, Any]:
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
        return result.model_dump()

    @mcp.tool()
    async def query_geographic_names_fi(
        ctx: Context,
        name: str | None = None,
        bbox: BBoxInput | None = None,
        place_type: str | None = None,
        limit: int = 10,
        include_geojson: bool = False,
    ) -> dict[str, Any]:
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
        return result.model_dump()

    @mcp.tool()
    async def query_forest_stands_fi(
        bbox: BBoxInput,
        ctx: Context,
        limit: int = 10,
    ) -> dict[str, Any]:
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
        return result.model_dump()

    @mcp.tool()
    async def query_protected_areas_fi(
        bbox: BBoxInput,
        ctx: Context,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Query open Finnish Natura 2000 and nature conservation protected sites from the
        Finnish Environment Institute (SYKE) INSPIRE WFS 2.0.0 API within a Finland
        bounding box (EPSG:4326 or EPSG:3067). Does not require an API key.
        """
        app_ctx: AppContext = ctx.request_context.lifespan_context
        result = await handle_query_protected_areas_fi(
            {"bbox": bbox.model_dump(), "limit": limit},
            client=app_ctx.syke_client,
        )
        return result.model_dump()

    @mcp.resource(CRS_REFERENCE_URI, mime_type="application/json")
    def crs_reference_resource() -> str:
        """Reference guide for Finnish Coordinate Reference Systems (EPSG:3067, EPSG:4326)."""
        return render_crs_reference_json()

    @mcp.resource(SOURCES_URI, mime_type="application/json")
    def sources_resource() -> str:
        """Catalog of supported Finnish open spatial data APIs and CC BY 4.0 licenses."""
        return render_sources_json()

    return mcp


def main() -> None:
    """CLI entrypoint supporting stdio (default) and streamable-http transports."""
    settings = Settings()
    server = create_server(settings)
    server.run(transport=settings.mcp_transport)


if __name__ == "__main__":
    main()
