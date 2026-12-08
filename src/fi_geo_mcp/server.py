"""MCP server entrypoint for fi-geo-mcp (stdio and stateless streamable-http)."""

from __future__ import annotations

import argparse
import datetime
import functools
import inspect
import json
import sys
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Annotated, Any, Literal, cast

import httpx
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver import Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import CallToolResult, ListToolsResult, TextContent, ToolAnnotations
from pydantic import AnyHttpUrl, BaseModel, Field
from starlette.requests import Request
from starlette.responses import JSONResponse

from fi_geo_mcp import __version__, prompts
from fi_geo_mcp.auth import Auth0TokenVerifier
from fi_geo_mcp.branding import ICONS
from fi_geo_mcp.clients.avoindata import AvoindataClient
from fi_geo_mcp.clients.base import build_async_http_client
from fi_geo_mcp.clients.copernicus import CopernicusClient
from fi_geo_mcp.clients.fmi import FmiClient
from fi_geo_mcp.clients.gtk import GtkClient
from fi_geo_mcp.clients.luke import LukeMvmiClient
from fi_geo_mcp.clients.metsakeskus import MetsakeskusClient
from fi_geo_mcp.clients.museovirasto import MuseovirastoClient
from fi_geo_mcp.clients.nls import NLSClient
from fi_geo_mcp.clients.syke import SykeClient
from fi_geo_mcp.config import Settings, configure_logging
from fi_geo_mcp.errors import ToolErrorResponse
from fi_geo_mcp.provenance import build_provenance, end_log, start_log, utc_now
from fi_geo_mcp.resources import (
    CRS_REFERENCE_URI,
    SOURCES_URI,
    get_crs_reference_data,
    get_sources_data,
    render_crs_reference_json,
    render_sources_json,
)
from fi_geo_mcp.schemas.common import (
    AroundPoint,
    BBoxInput,
    NetworkOutput,
    NoInput,
    SupportedCRS,
    WGS84Point,
)
from fi_geo_mcp.schemas.constraints import GetSiteConstraintsInput, GetSiteConstraintsOutput
from fi_geo_mcp.schemas.crs import (
    TransformCoordinatesInput,
    TransformCoordinatesOutput,
    TransformPointInput,
)
from fi_geo_mcp.schemas.datasets import SearchDatasetsInput, SearchDatasetsOutput
from fi_geo_mcp.schemas.environment import QueryProtectedAreasInput, QueryProtectedAreasOutput
from fi_geo_mcp.schemas.forest_inventory import (
    GetForestInventoryInput,
    GetForestInventoryOutput,
)
from fi_geo_mcp.schemas.forestry import (
    QueryForestStandsInput,
    QueryForestStandsOutput,
    QueryHarvestNoticesInput,
    QueryHarvestNoticesOutput,
    QueryKeyHabitatsInput,
    QueryKeyHabitatsOutput,
)
from fi_geo_mcp.schemas.geocoding import (
    GeocodePlaceInput,
    GeocodePlaceOutput,
    GeocodeSource,
    ReverseGeocodeInput,
    ReverseGeocodeOutput,
    SupportedLang,
)
from fi_geo_mcp.schemas.geographic_names import (
    QueryGeographicNamesInput,
    QueryGeographicNamesOutput,
)
from fi_geo_mcp.schemas.geoprocessing import (
    GeoJSONGeometry,
    GeoOperation,
    RunGeoOperationInput,
    RunGeoOperationOutput,
)
from fi_geo_mcp.schemas.heritage import (
    HeritageCategory,
    QueryHeritageSitesInput,
    QueryHeritageSitesOutput,
)
from fi_geo_mcp.schemas.hydrology import (
    HydrologyTheme,
    QueryGroundwaterFloodInput,
    QueryGroundwaterFloodOutput,
)
from fi_geo_mcp.schemas.output import (
    ExportFormat,
    ExportInput,
    ExportOutput,
    GeoJSONFeature,
    RenderMapInput,
    RenderMapOutput,
)
from fi_geo_mcp.schemas.property import LookupPropertyInput, LookupPropertyOutput
from fi_geo_mcp.schemas.soil import QuerySoilInput, QuerySoilOutput, SoilScale
from fi_geo_mcp.schemas.terrain import GetTerrainInput, GetTerrainOutput
from fi_geo_mcp.schemas.vegetation import GetVegetationIndexInput, GetVegetationIndexOutput
from fi_geo_mcp.schemas.weather import GetGroundConditionsInput, GetGroundConditionsOutput
from fi_geo_mcp.setup_check import format_report, setup_report
from fi_geo_mcp.tools.constraints import handle_get_site_constraints_fi
from fi_geo_mcp.tools.crs import handle_transform_coordinates
from fi_geo_mcp.tools.datasets import handle_search_datasets_fi
from fi_geo_mcp.tools.environment import handle_query_protected_areas_fi
from fi_geo_mcp.tools.forest_inventory import handle_get_forest_inventory_fi
from fi_geo_mcp.tools.forestry import (
    handle_query_forest_stands_fi,
    handle_query_harvest_notices_fi,
    handle_query_key_habitats_fi,
)
from fi_geo_mcp.tools.geocoding import handle_geocode_place_fi, handle_reverse_geocode_fi
from fi_geo_mcp.tools.geographic_names import handle_query_geographic_names_fi
from fi_geo_mcp.tools.geoprocessing import handle_run_geo_operation_fi
from fi_geo_mcp.tools.heritage import handle_query_heritage_sites_fi
from fi_geo_mcp.tools.hydrology import handle_query_groundwater_flood_fi
from fi_geo_mcp.tools.output import handle_export_fi, handle_render_map_fi
from fi_geo_mcp.tools.property import handle_lookup_property_fi
from fi_geo_mcp.tools.soil import handle_query_soil_fi
from fi_geo_mcp.tools.terrain import handle_get_terrain_fi
from fi_geo_mcp.tools.vegetation import handle_get_vegetation_index_fi
from fi_geo_mcp.tools.weather import handle_get_ground_conditions_fi
from fi_geo_mcp.toolsets import parse_toolsets


def _dump(model: BaseModel | None) -> dict[str, Any] | None:
    """Dump an optional nested input model for a handler payload."""
    return model.model_dump() if model is not None else None


SERVER_INSTRUCTIONS = (
    "fi-geo-mcp provides Finnish open spatial data and deterministic CRS utilities. "
    "Axis order is always (x=lon, y=lat) for EPSG:4326 and (x=easting, y=northing) for "
    "EPSG:3067 (ETRS-TM35FIN). Use transform_coordinates offline without an API key. "
    "For Finnish street addresses via NLS open geocoding, prefer "
    "sources=['interpolated-road-addresses']. NLS tools (geocoding, place names, "
    "property, terrain) need the caller's own NLS API key; get_vegetation_index_fi needs "
    "the caller's own Copernicus client; all other tools need no key. Area tools take "
    "either a bbox (EPSG:4326 or EPSG:3067) or around={x, y, radius_m}, a point with a "
    "radius in metres; around is the easy choice for 'what is near this place' and returns "
    "only features within radius_m, each with its distance_m. Area results carry "
    "result_status (found, none_found, not_mapped, partial, truncated) and limitations: "
    "never present not_mapped, partial or truncated results as proof that something is "
    "absent. Every "
    "result carries an attribution string from its data provider (NLS, Metsakeskus, "
    "Luke, SYKE, Museovirasto, GTK, FMI, avoindata.suomi.fi, Copernicus): always "
    "reproduce it when presenting the data."
)

_OFFLINE_READONLY_ANNOTATIONS = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=False,
)

_OPEN_WORLD_READONLY_ANNOTATIONS = ToolAnnotations(
    read_only_hint=True,
    destructive_hint=False,
    idempotent_hint=True,
    open_world_hint=True,
)


def _input_schema_from[F: Callable[..., Any]](model: type[BaseModel]) -> Callable[[F], F]:
    """Advertise a tool's parameters with the bounds and descriptions of its input model.

    MCPServer derives the published input schema from the function signature, while the
    handlers validate against `model`. Copying each matching field's type, constraints, and
    description into the signature keeps the schema clients see identical to what is enforced.
    """

    def apply(func: F) -> F:
        signature = inspect.signature(func, eval_str=True)
        parameters = []
        for param in signature.parameters.values():
            field = model.model_fields.get(param.name)
            if field is not None:
                param = param.replace(
                    annotation=Annotated[
                        (field.annotation, *field.metadata, Field(description=field.description))
                    ]
                )
            parameters.append(param)
        func.__signature__ = signature.replace(parameters=parameters)  # type: ignore[attr-defined]
        return func

    return apply


ResponseFormat = Literal["concise", "detailed"]

_RESPONSE_FORMAT_PARAM = inspect.Parameter(
    "response_format",
    inspect.Parameter.KEYWORD_ONLY,
    default="concise",
    annotation=Annotated[
        ResponseFormat,
        Field(
            description=(
                "'concise' (default) summarises provenance as sources and a request count; "
                "'detailed' also lists every upstream request URL and status, for citing or "
                "repeating the query."
            )
        ),
    ],
)


def _returns_network_output(fn: Callable[..., Any]) -> bool:
    returned = inspect.signature(fn, eval_str=True).return_annotation
    return isinstance(returned, type) and issubclass(returned, NetworkOutput)


def _with_provenance[F: Callable[..., Any]](fn: F) -> F:
    """Run a networked tool with an upstream request log and attach it as `provenance`.

    Also publishes a `response_format` parameter that controls how much of the log is returned.
    """

    @functools.wraps(fn)
    async def wrapper(
        *args: Any, response_format: ResponseFormat = "concise", **kwargs: Any
    ) -> Any:
        retrieved_at = utc_now()
        log, token = start_log()
        try:
            result = await fn(*args, **kwargs)
        finally:
            end_log(token)
        if isinstance(result, NetworkOutput):
            result.provenance = build_provenance(
                log, retrieved_at, detailed=response_format == "detailed"
            )
        return result

    signature = inspect.signature(fn, eval_str=True)
    wrapper.__signature__ = signature.replace(  # type: ignore[attr-defined]
        parameters=[*signature.parameters.values(), _RESPONSE_FORMAT_PARAM]
    )
    return wrapper  # type: ignore[return-value]


def _connection_toolsets(request: Any) -> frozenset[str] | None:
    """Tools allowed by a `?toolsets=` query parameter on the HTTP MCP URL, or None for all."""
    query = getattr(request, "query_params", None)
    if query is None:
        return None
    return parse_toolsets(query.get("toolsets"), strict=False)


def _app_context(ctx: Context) -> AppContext:
    """The lifespan context of the current request (the SDK types it as a plain dict)."""
    return cast(AppContext, ctx.request_context.lifespan_context)


def _unwrap_or_raise[T](result: T | ToolErrorResponse) -> T:
    """Return typed output for structuredContent or raise ToolError (isError=True)."""
    if isinstance(result, ToolErrorResponse):
        raise ToolError(result.model_dump_json())
    return result


def _resolve_nls_credentials(ctx: Context, app_ctx: AppContext) -> tuple[str | None, bool]:
    """Resolve per-request NLS API key without mutating shared server state.

    - In streamable-http mode (HTTP Request present): read `X-NLS-API-Key` header;
      only fall back to server env `NLS_API_KEY` if `nls_allow_env_key_fallback=True`.
    - In stdio mode (no HTTP Request): always use server env `NLS_API_KEY`.
    """
    http_request = ctx.request_context.request
    if http_request is not None and hasattr(http_request, "headers"):
        header_key = http_request.headers.get("x-nls-api-key")
        cleaned = header_key.strip() if isinstance(header_key, str) else ""
        return (cleaned or None), app_ctx.settings.nls_allow_env_key_fallback
    return None, True


def _resolve_copernicus_credentials(
    ctx: Context, app_ctx: AppContext
) -> tuple[str | None, str | None]:
    """Caller's Copernicus OAuth client: request headers over HTTP, env only in stdio.

    Over streamable-http there is deliberately no fallback to a server credential.
    """
    http_request = ctx.request_context.request
    if http_request is not None and hasattr(http_request, "headers"):
        client_id = (http_request.headers.get("x-copernicus-client-id") or "").strip()
        secret = (http_request.headers.get("x-copernicus-client-secret") or "").strip()
        return (client_id or None), (secret or None)
    cfg = app_ctx.settings
    secret_value = cfg.copernicus_client_secret
    secret = secret_value.get_secret_value().strip() if secret_value is not None else ""
    return (cfg.copernicus_client_id or "").strip() or None, secret or None


def _connection_setup(request: Any, settings: Settings) -> dict[str, Any]:
    """Tool readiness for one connection: its own keys and its toolset selection.

    Mirrors _resolve_nls_credentials and _resolve_copernicus_credentials: over HTTP the
    request headers count (and the server's NLS key only with the fallback enabled); without
    an HTTP request (stdio) the server's environment counts.
    """
    env = environment_credentials(settings)
    headers = getattr(request, "headers", None)
    if headers is not None:
        nls = bool((headers.get("x-nls-api-key") or "").strip()) or (
            settings.nls_allow_env_key_fallback and env["nls"]
        )
        copernicus = bool((headers.get("x-copernicus-client-id") or "").strip()) and bool(
            (headers.get("x-copernicus-client-secret") or "").strip()
        )
    else:
        nls, copernicus = env["nls"], env["copernicus"]
    enabled = parse_toolsets(settings.fi_geo_toolsets, strict=False)
    connection = _connection_toolsets(request)
    if connection is not None:
        enabled = connection if enabled is None else enabled & connection
    return setup_report(available={"nls": nls, "copernicus": copernicus}, enabled_tools=enabled)


@dataclass(frozen=True)
class HttpOptions:
    """Fixed streamable-http policy: stateless, JSON responses, capped request bodies."""

    host: str
    port: int
    transport_security: TransportSecuritySettings
    stateless_http: bool = True
    json_response: bool = True
    max_request_body_size: int = 4 * 1024 * 1024

    def app_kwargs(self) -> dict[str, Any]:
        return {
            "host": self.host,
            "stateless_http": self.stateless_http,
            "json_response": self.json_response,
            "max_request_body_size": self.max_request_body_size,
            "transport_security": self.transport_security,
        }


def _compact_json_text(result: Any) -> Any:
    """Re-serialize JSON text content without indentation.

    The SDK renders each answer as indented JSON text, which is what most clients pass to
    the model; compact JSON carries the same data in about 30% fewer tokens. Text that is
    not JSON (errors, notices) and structuredContent are left as they are.
    """
    if not isinstance(result, CallToolResult):
        return result
    content: list[Any] = []
    for block in result.content:
        if isinstance(block, TextContent):
            try:
                data = json.loads(block.text)
            except ValueError:
                pass
            else:
                if isinstance(data, (dict, list)):
                    compact = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
                    block = block.model_copy(update={"text": compact})
        content.append(block)
    result.content = content
    return result


class FiGeoMCPServer(MCPServer):
    """MCPServer that always applies fi-geo-mcp's HTTP transport policy.

    MCP SDK 2.x moved transport settings from the constructor to `run()` /
    `streamable_http_app()`; this keeps them in one place so tests and production share them.
    """

    def __init__(self, *, http_options: HttpOptions, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.http_options = http_options

    def tool(self, *args: Any, **kwargs: Any) -> Callable[[Any], Any]:
        """Register a tool; networked tools get `provenance` and a `response_format` option."""
        register = super().tool(*args, **kwargs)

        def decorator(fn: Any) -> Any:
            if _returns_network_output(fn):
                return register(_with_provenance(fn))
            return register(fn)

        return decorator

    async def _handle_list_tools(self, ctx: Any, params: Any) -> ListToolsResult:
        result = await super()._handle_list_tools(ctx, params)
        allowed = _connection_toolsets(ctx.request)
        if allowed is not None:
            result.tools = [tool for tool in result.tools if tool.name in allowed]
        return result

    async def _handle_call_tool(self, ctx: Any, params: Any) -> Any:
        allowed = _connection_toolsets(ctx.request)
        if allowed is not None and params.name not in allowed:
            return CallToolResult(
                content=[
                    TextContent(
                        type="text",
                        text=f"Tool {params.name!r} is not in the toolsets enabled for this "
                        "connection (see the ?toolsets= parameter).",
                    )
                ],
                is_error=True,
            )
        return _compact_json_text(await super()._handle_call_tool(ctx, params))

    def streamable_http_app(self, **overrides: Any) -> Any:
        # The fixed policy wins over caller (or SDK runner) defaults.
        return super().streamable_http_app(**{**overrides, **self.http_options.app_kwargs()})

    def run(self, transport: Any = "stdio", **kwargs: Any) -> None:
        if transport == "streamable-http":
            kwargs = {**kwargs, **self.http_options.app_kwargs(), "port": self.http_options.port}
        super().run(transport, **kwargs)


@dataclass
class AppContext:
    """Lifespan-scoped shared resources injected into MCP tool handlers."""

    settings: Settings
    http_client: httpx.AsyncClient
    nls_client: NLSClient
    metsakeskus_client: MetsakeskusClient
    syke_client: SykeClient
    museovirasto_client: MuseovirastoClient
    fmi_client: FmiClient
    avoindata_client: AvoindataClient
    gtk_client: GtkClient
    copernicus_client: CopernicusClient
    luke_client: LukeMvmiClient


def create_server(settings: Settings | None = None) -> FiGeoMCPServer:
    """Create and wire the MCP server with typed tools, annotations, resources, and prompts."""
    cfg = settings or Settings()
    logger = configure_logging(cfg)
    auth0_verifier: Auth0TokenVerifier | None = None
    auth_settings: AuthSettings | None = None
    if cfg.mcp_auth_required:
        if cfg.mcp_transport != "streamable-http":
            raise ValueError("MCP bearer authentication is only supported for streamable HTTP.")
        if not cfg.auth0_issuer_url or not cfg.auth0_audience:
            raise ValueError(
                "AUTH0_ISSUER_URL and AUTH0_AUDIENCE are required when "
                "MCP_AUTH_REQUIRED is enabled."
            )
        if cfg.auth0_audience.rstrip("/") != cfg.mcp_resource_url.rstrip("/"):
            raise ValueError(
                "AUTH0_AUDIENCE must equal MCP_RESOURCE_URL: MCP clients request tokens for "
                "the advertised resource URL (RFC 8707)."
            )
        auth0_verifier = Auth0TokenVerifier(
            issuer_url=cfg.auth0_issuer_url,
            audience=cfg.auth0_audience,
        )
        auth_settings = AuthSettings(
            issuer_url=AnyHttpUrl(cfg.auth0_issuer_url),
            resource_server_url=AnyHttpUrl(cfg.mcp_resource_url),
            validate_token_resource=True,
        )

    @asynccontextmanager
    async def lifespan(_server: MCPServer) -> AsyncIterator[AppContext]:
        logger.info("Starting fi-geo-mcp server (transport=%s)", cfg.mcp_transport)
        try:
            async with build_async_http_client(
                timeout_seconds=cfg.nls_timeout_seconds
            ) as http_client:
                nls_client = NLSClient(settings=cfg, http_client=http_client)
                metsakeskus_client = MetsakeskusClient(settings=cfg, http_client=http_client)
                syke_client = SykeClient(settings=cfg, http_client=http_client)
                yield AppContext(
                    settings=cfg,
                    http_client=http_client,
                    nls_client=nls_client,
                    metsakeskus_client=metsakeskus_client,
                    syke_client=syke_client,
                    museovirasto_client=MuseovirastoClient(settings=cfg, http_client=http_client),
                    fmi_client=FmiClient(settings=cfg, http_client=http_client),
                    avoindata_client=AvoindataClient(settings=cfg, http_client=http_client),
                    gtk_client=GtkClient(settings=cfg, http_client=http_client),
                    copernicus_client=CopernicusClient(settings=cfg, http_client=http_client),
                    luke_client=LukeMvmiClient(settings=cfg, http_client=http_client),
                )
        finally:
            if auth0_verifier is not None:
                await auth0_verifier.aclose()
            logger.info("Stopped fi-geo-mcp server")

    mcp = FiGeoMCPServer(
        name="fi-geo-mcp",
        instructions=SERVER_INSTRUCTIONS,
        website_url="https://david-adegbola.github.io/fi-geo-mcp/",
        icons=ICONS,
        version=__version__,
        token_verifier=auth0_verifier,
        auth=auth_settings,
        lifespan=lifespan,
        http_options=HttpOptions(
            host=cfg.mcp_host,
            port=cfg.mcp_port,
            transport_security=TransportSecuritySettings(
                allowed_hosts=cfg.mcp_allowed_hosts,
                allowed_origins=cfg.mcp_allowed_origins,
            ),
        ),
    )

    @mcp.tool(
        title="Transform Finnish Coordinates (EPSG:4326 <-> EPSG:3067)",
        annotations=_OFFLINE_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(TransformCoordinatesInput)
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
    @_input_schema_from(GeocodePlaceInput)
    async def geocode_place_fi(
        query: str,
        ctx: Context,
        sources: list[GeocodeSource] | None = None,
        region: str | None = None,
        bbox: BBoxInput | None = None,
        near: WGS84Point | None = None,
        lang: SupportedLang = "fi",
        limit: int = 5,
    ) -> GeocodePlaceOutput:
        """Search Finnish place names, street addresses, or cadastral identifiers using
        the National Land Survey of Finland (NLS) Geocoding API v2. Returns normalized
        results with both WGS84 (EPSG:4326) and ETRS-TM35FIN (EPSG:3067) coordinates,
        municipality, source layer, match confidence, and an ambiguity flag. For ambiguous
        names, use region as search context, bbox to restrict the area, or near to prioritize
        nearby candidates.
        """
        app_ctx = _app_context(ctx)
        header_key, allow_fallback = _resolve_nls_credentials(ctx, app_ctx)
        result = await handle_geocode_place_fi(
            {
                "query": query,
                "sources": sources,
                "region": region,
                "bbox": bbox.model_dump() if bbox is not None else None,
                "near": near.model_dump() if near is not None else None,
                "lang": lang,
                "limit": limit,
            },
            client=app_ctx.nls_client,
            secret_value=app_ctx.settings.get_nls_api_key_value(),
            api_key_override=header_key,
            allow_env_fallback=allow_fallback,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Reverse Geocode Finnish Coordinates (NLS)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(ReverseGeocodeInput)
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
        app_ctx = _app_context(ctx)
        header_key, allow_fallback = _resolve_nls_credentials(ctx, app_ctx)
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
            api_key_override=header_key,
            allow_env_fallback=allow_fallback,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Query NLS Geographic Names Register",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(QueryGeographicNamesInput)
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
        app_ctx = _app_context(ctx)
        header_key, allow_fallback = _resolve_nls_credentials(ctx, app_ctx)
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
            api_key_override=header_key,
            allow_env_fallback=allow_fallback,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Query Finnish Forest Stands (Metsakeskus)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(QueryForestStandsInput)
    async def query_forest_stands_fi(
        ctx: Context,
        bbox: BBoxInput | None = None,
        around: AroundPoint | None = None,
        limit: int = 10,
    ) -> QueryForestStandsOutput:
        """Query open Finnish forest stand data from the Finnish Forest Centre (Metsakeskus)
        WFS 2.0.0 API within a Finland bounding box (EPSG:4326 or EPSG:3067). Does not
        require an API key. Returns concise stand summaries (area, species, fertility,
        development class, age, height, timber volume, and dual-CRS centroid).
        """
        app_ctx = _app_context(ctx)
        result = await handle_query_forest_stands_fi(
            {"bbox": _dump(bbox), "around": _dump(around), "limit": limit},
            client=app_ctx.metsakeskus_client,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Query Finnish Harvest Notices (Metsakeskus)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(QueryHarvestNoticesInput)
    async def query_harvest_notices_fi(
        ctx: Context,
        bbox: BBoxInput | None = None,
        around: AroundPoint | None = None,
        current_only: bool = True,
        limit: int = 10,
    ) -> QueryHarvestNoticesOutput:
        """Query forest-use declarations (metsankayttoilmoitukset, i.e. harvest notices) from
        the Finnish Forest Centre (Metsakeskus) open WFS within a Finland bounding box, newest
        first. Returns notice number, arrival date, whether it is in force, area, cutting
        purpose/method codes, and dual-CRS centroid. No API key required.
        """
        app_ctx = _app_context(ctx)
        result = await handle_query_harvest_notices_fi(
            {
                "bbox": _dump(bbox),
                "around": _dump(around),
                "current_only": current_only,
                "limit": limit,
            },
            client=app_ctx.metsakeskus_client,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Query Finnish Key Forest Habitats (Metsakeskus)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(QueryKeyHabitatsInput)
    async def query_key_habitats_fi(
        ctx: Context,
        bbox: BBoxInput | None = None,
        around: AroundPoint | None = None,
        limit: int = 10,
    ) -> QueryKeyHabitatsOutput:
        """Query valuable forest habitat patches (erityisen tarkeat elinymparistot, e.g. Forest
        Act section 10 key habitats) recorded by the Finnish Forest Centre (Metsakeskus) within
        a Finland bounding box. These constrain harvesting. Returns habitat type and cutting
        restriction codes, area, survey date, and dual-CRS centroid. No API key required.
        """
        app_ctx = _app_context(ctx)
        result = await handle_query_key_habitats_fi(
            {"bbox": _dump(bbox), "around": _dump(around), "limit": limit},
            client=app_ctx.metsakeskus_client,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Query Finnish Protected Cultural Heritage Sites (Museovirasto)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(QueryHeritageSitesInput)
    async def query_heritage_sites_fi(
        ctx: Context,
        bbox: BBoxInput | None = None,
        around: AroundPoint | None = None,
        categories: list[HeritageCategory] | None = None,
        limit: int = 10,
    ) -> QueryHeritageSitesOutput:
        """Query protected cultural heritage from the Finnish Heritage Agency (Museovirasto)
        within a Finland bounding box: ancient monuments (protected by the Antiquities Act),
        other heritage sites, nationally significant built cultural environments (RKY),
        protected buildings, and World Heritage sites. Returns name, category, type, dating,
        municipality, official register link, and dual-CRS centroid. No API key required.
        """
        app_ctx = _app_context(ctx)
        result = await handle_query_heritage_sites_fi(
            {
                "bbox": _dump(bbox),
                "around": _dump(around),
                "categories": categories,
                "limit": limit,
            },
            client=app_ctx.museovirasto_client,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Ground & Weather Conditions for a Finnish Site (FMI)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(GetGroundConditionsInput)
    async def get_ground_conditions_fi(
        x: float,
        y: float,
        ctx: Context,
        crs: SupportedCRS = "EPSG:4326",
        days: int = 7,
        include_forecast: bool = True,
    ) -> GetGroundConditionsOutput:
        """Summarise recent ground and weather conditions at a Finnish site from Finnish
        Meteorological Institute (FMI) open data: daily snow depth, temperature, and
        precipitation at the nearest station, plus a 48-hour point forecast. Useful for judging
        whether forest ground can carry machinery. No API key required.
        """
        app_ctx = _app_context(ctx)
        result = await handle_get_ground_conditions_fi(
            {"x": x, "y": y, "crs": crs, "days": days, "include_forecast": include_forecast},
            client=app_ctx.fmi_client,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Query Finnish Soil Types (GTK)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(QuerySoilInput)
    async def query_soil_fi(
        ctx: Context,
        bbox: BBoxInput | None = None,
        around: AroundPoint | None = None,
        scale: SoilScale = "200k",
        limit: int = 10,
    ) -> QuerySoilOutput:
        """Query soil types from the Geological Survey of Finland (GTK) superficial deposits
        map within a Finland bounding box: surface and base soil type (e.g. Savi, Moreeni,
        Saraturve), a coarse class (bedrock, till, coarse/fine grained, organic/peat, water),
        whether it is peat, polygon area, and centroid. Use for peat vs mineral soil,
        bearing capacity and drainage questions. Scale 200k covers all of Finland; 20k is
        detailed but not nationwide. Results capped at 25. No API key required.
        """
        app_ctx = _app_context(ctx)
        result = await handle_query_soil_fi(
            {"bbox": bbox, "around": around, "scale": scale, "limit": limit},
            client=app_ctx.gtk_client,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Run a Geometry Operation (area, length, distance, buffer, intersection)",
        annotations=_OFFLINE_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(RunGeoOperationInput)
    async def run_geo_operation_fi(
        operation: GeoOperation,
        geometry: GeoJSONGeometry,
        geometry_b: GeoJSONGeometry | None = None,
        crs: SupportedCRS = "EPSG:4326",
        buffer_m: float | None = None,
    ) -> RunGeoOperationOutput:
        """Run one fixed geometry operation on GeoJSON geometries in Finland, offline:
        area (m2 and ha), length or perimeter (m), distance between two geometries (m),
        buffer by buffer_m metres, or intersection of two geometries (with overlap area).
        Measurements are planar in ETRS-TM35FIN. Inputs in EPSG:4326 or EPSG:3067, up to
        5000 vertices in total; invalid polygons are repaired and noted. Use it on results
        from other tools, e.g. the overlap of a stand with a protected area.
        """
        result = await handle_run_geo_operation_fi(
            {
                "operation": operation,
                "geometry": geometry,
                "geometry_b": geometry_b,
                "crs": crs,
                "buffer_m": buffer_m,
            }
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Render a Static Map (SVG)",
        annotations=_OFFLINE_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(RenderMapInput)
    async def render_map_fi(
        features: list[GeoJSONFeature],
        crs: SupportedCRS = "EPSG:4326",
        title: str | None = None,
        label_property: str = "name",
        attributions: list[str] | None = None,
        width: int = 800,
    ) -> RenderMapOutput:
        """Render GeoJSON features in Finland (e.g. stands, protected areas, heritage sites
        from other tools) as a standalone static SVG map in ETRS-TM35FIN, with labels, a
        scale bar, a north arrow, and the data attributions you pass (CC BY 4.0 sources
        require them). Offline; up to 500 features and 20000 vertices. Returns the SVG text
        to save as a .svg file or show to the user.
        """
        result = await handle_render_map_fi(
            {
                "features": features,
                "crs": crs,
                "title": title,
                "label_property": label_property,
                "attributions": attributions,
                "width": width,
            }
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Export Features as GeoJSON or CSV",
        annotations=_OFFLINE_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(ExportInput)
    async def export_fi(
        features: list[GeoJSONFeature],
        crs: SupportedCRS = "EPSG:4326",
        format: ExportFormat = "geojson",
        output_crs: SupportedCRS = "EPSG:4326",
        filename: str = "fi-geo-export",
    ) -> ExportOutput:
        """Export GeoJSON features in Finland as a GeoJSON FeatureCollection or a CSV with
        properties and a geometry_wkt column, in EPSG:4326 or EPSG:3067. Offline; up to 500
        features and 20000 vertices. Returns the file content, file name and MIME type so
        the user can save it; CSV cells that look like spreadsheet formulas are escaped.
        """
        result = await handle_export_fi(
            {
                "features": features,
                "crs": crs,
                "format": format,
                "output_crs": output_crs,
                "filename": filename,
            }
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Check Finnish Site Constraints (protected, habitat, heritage, water)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(GetSiteConstraintsInput)
    async def get_site_constraints_fi(
        ctx: Context,
        bbox: BBoxInput | None = None,
        around: AroundPoint | None = None,
        buffer_m: int = 0,
        limit: int = 5,
    ) -> GetSiteConstraintsOutput:
        """One-call screening of a Finnish site (e.g. before harvesting, drainage or
        building) for constraints: SYKE protected areas and Natura 2000, Metsäkeskus key
        habitats, Museovirasto protected heritage, SYKE groundwater areas, 1/100-year river
        and sea flood zones, and watercourses. Optional buffer_m widens the search. Returns
        true/false flags per layer plus up to `limit` items each; a failed layer gives a
        warning and a null flag instead of failing the call. Screening only, not a legal
        determination. No API key required.
        """
        app_ctx = _app_context(ctx)
        result = await handle_get_site_constraints_fi(
            {"bbox": bbox, "around": around, "buffer_m": buffer_m, "limit": limit},
            syke=app_ctx.syke_client,
            metsakeskus=app_ctx.metsakeskus_client,
            museovirasto=app_ctx.museovirasto_client,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Query Finnish Groundwater Areas & Flood Hazard (SYKE)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(QueryGroundwaterFloodInput)
    async def query_groundwater_flood_fi(
        ctx: Context,
        bbox: BBoxInput | None = None,
        around: AroundPoint | None = None,
        include: list[HydrologyTheme] | None = None,
        limit: int = 10,
    ) -> QueryGroundwaterFloodOutput:
        """Query SYKE groundwater areas and flood hazard maps within a Finland bounding box.
        Groundwater: classified groundwater areas and recharge zones with class (1 =
        important for water supply), status and risk, which restrict forestry chemicals,
        drainage and earthworks. Flood: whether river and sea flood hazard mapping covers the
        bbox, which 1/20, 1/100 and 1/1000-year flood zones intersect it (with depth
        classes), and significant flood risk areas. Unmapped is not the same as no flood
        risk. A failed layer is reported in warnings. No API key required.
        """
        app_ctx = _app_context(ctx)
        result = await handle_query_groundwater_flood_fi(
            {"bbox": bbox, "around": around, "include": include, "limit": limit},
            client=app_ctx.syke_client,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Look Up a Finnish Property (NLS Cadastral Register)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(LookupPropertyInput)
    async def lookup_property_fi(
        ctx: Context,
        property_id: str | None = None,
        x: float | None = None,
        y: float | None = None,
        crs: SupportedCRS = "EPSG:4326",
        include_geometry: bool = False,
        limit: int = 20,
    ) -> LookupPropertyOutput:
        """Look up a Finnish real-estate property (kiinteistö) in the National Land Survey
        (NLS) open cadastral data, by property ID (e.g. 49-452-2-1321) or by a point.
        Returns the 14-digit and hyphenated property ID, municipality code, its parcels
        (palstat) with area in hectares and centroid, total area, and optional boundaries.
        No owner data. Requires your own free NLS API key (X-NLS-API-Key header over HTTP).
        """
        app_ctx = _app_context(ctx)
        header_key, allow_fallback = _resolve_nls_credentials(ctx, app_ctx)
        result = await handle_lookup_property_fi(
            {
                "property_id": property_id,
                "x": x,
                "y": y,
                "crs": crs,
                "include_geometry": include_geometry,
                "limit": limit,
            },
            client=app_ctx.nls_client,
            secret_value=app_ctx.settings.get_nls_api_key_value(),
            api_key_override=header_key,
            allow_env_fallback=allow_fallback,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Get Terrain Elevation, Slope and Aspect in Finland (NLS)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(GetTerrainInput)
    async def get_terrain_fi(
        ctx: Context,
        x: float | None = None,
        y: float | None = None,
        crs: SupportedCRS = "EPSG:4326",
        bbox: BBoxInput | None = None,
    ) -> GetTerrainOutput:
        """Terrain summary from the NLS 2 m laser-scanned elevation model. For a point:
        elevation (N2000), slope and aspect over 40 m, and local min/max. For a bbox (each
        side up to 10 km): min/mean/max elevation, relief, lowest and highest points, slope
        statistics and classes, and aspect shares. Use for drainage, building sites,
        harvesting terrain and frost hollows. No raw raster is returned. Requires your own
        free NLS API key (X-NLS-API-Key header over HTTP).
        """
        app_ctx = _app_context(ctx)
        header_key, allow_fallback = _resolve_nls_credentials(ctx, app_ctx)
        result = await handle_get_terrain_fi(
            {
                "x": x,
                "y": y,
                "crs": crs,
                "bbox": bbox.model_dump() if bbox is not None else None,
            },
            client=app_ctx.nls_client,
            secret_value=app_ctx.settings.get_nls_api_key_value(),
            api_key_override=header_key,
            allow_env_fallback=allow_fallback,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Get Forest Inventory Estimates at a Finnish Point (Luke MS-NFI)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(GetForestInventoryInput)
    async def get_forest_inventory_fi(
        x: float,
        y: float,
        ctx: Context,
        crs: SupportedCRS = "EPSG:4326",
        window_pixels: Literal[1, 3, 5, 7, 9] = 3,
    ) -> GetForestInventoryOutput:
        """Forest estimates for any point in Finland from the Luke Multi-source National
        Forest Inventory 2023 rasters (16 m pixels), averaged over a small window: land
        class, site main class (mineral soil or mire type), site fertility class, stand age,
        mean height and diameter, basal area, canopy cover, and growing stock volume in total
        and by pine, spruce, birch and other broad-leaved trees, with the dominant species.
        Covers all forestry land, including private forests without stand data. Estimates
        are satellite-based with large per-pixel errors. No API key required.
        """
        app_ctx = _app_context(ctx)
        result = await handle_get_forest_inventory_fi(
            {"x": x, "y": y, "crs": crs, "window_pixels": window_pixels},
            client=app_ctx.luke_client,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Get Sentinel-2 Vegetation Index (NDVI) for a Finnish Area",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(GetVegetationIndexInput)
    async def get_vegetation_index_fi(
        area: GeoJSONGeometry,
        start_date: datetime.date,
        end_date: datetime.date,
        ctx: Context,
        crs: SupportedCRS = "EPSG:4326",
        interval_days: int = 10,
        max_cloud_coverage: int = 40,
    ) -> GetVegetationIndexOutput:
        """Sentinel-2 NDVI time series (mean, min, max, std dev per interval) for a polygon
        in Finland of up to 25 km2 over up to 366 days, from the Copernicus Data Space
        Statistical API, with clouds, shadows and snow masked. Use for vegetation vigour,
        clear-cut or damage detection, and regrowth. Requires your own Copernicus Data
        Space OAuth client in the X-Copernicus-Client-Id and X-Copernicus-Client-Secret
        headers; it is used only for this call. Each call uses your Copernicus quota.
        """
        app_ctx = _app_context(ctx)
        client_id, client_secret = _resolve_copernicus_credentials(ctx, app_ctx)
        result = await handle_get_vegetation_index_fi(
            {
                "area": area,
                "crs": crs,
                "start_date": start_date,
                "end_date": end_date,
                "interval_days": interval_days,
                "max_cloud_coverage": max_cloud_coverage,
            },
            client=app_ctx.copernicus_client,
            client_id=client_id,
            client_secret=client_secret,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Search Finnish Open Datasets (avoindata.suomi.fi)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(SearchDatasetsInput)
    async def search_datasets_fi(
        query: str,
        ctx: Context,
        lang: SupportedLang = "fi",
        limit: int = 10,
    ) -> SearchDatasetsOutput:
        """Search the Finnish national open data catalogue (avoindata.suomi.fi) for datasets
        and APIs, e.g. to find a source not covered by the other tools. Returns title,
        publisher, license, formats, last-modified date, a short description, the catalogue
        page, and publisher resource/API URLs. Metadata only: never downloads dataset
        contents. No API key required.
        """
        app_ctx = _app_context(ctx)
        result = await handle_search_datasets_fi(
            {"query": query, "lang": lang, "limit": limit},
            client=app_ctx.avoindata_client,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Query Finnish Protected Areas & Natura 2000 (SYKE)",
        annotations=_OPEN_WORLD_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(QueryProtectedAreasInput)
    async def query_protected_areas_fi(
        ctx: Context,
        bbox: BBoxInput | None = None,
        around: AroundPoint | None = None,
        limit: int = 10,
    ) -> QueryProtectedAreasOutput:
        """Query open Finnish Natura 2000 and nature conservation protected sites from the
        Finnish Environment Institute (SYKE) INSPIRE WFS 2.0.0 API within a Finland
        bounding box (EPSG:4326 or EPSG:3067). Does not require an API key.
        """
        app_ctx = _app_context(ctx)
        result = await handle_query_protected_areas_fi(
            {"bbox": _dump(bbox), "around": _dump(around), "limit": limit},
            client=app_ctx.syke_client,
        )
        return _unwrap_or_raise(result)

    @mcp.tool(
        title="Finnish CRS Reference (resource fallback)",
        annotations=_OFFLINE_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(NoInput)
    def get_crs_reference_fi() -> dict[str, Any]:
        """Return the Finnish CRS reference (EPSG:3067 and EPSG:4326 axis order, units, and
        Finland bounds). Same content as the fi-geo://crs/reference resource, for clients
        that cannot read MCP resources. Offline; no API key required.
        """
        return get_crs_reference_data()

    @mcp.tool(
        title="Data Sources & Licenses (resource fallback)",
        annotations=_OFFLINE_READONLY_ANNOTATIONS,
        structured_output=True,
    )
    @_input_schema_from(NoInput)
    def get_data_sources_fi(ctx: Context) -> dict[str, Any]:
        """Return the catalog of upstream Finnish open data sources, endpoints, API-key
        requirements, licenses, and required attribution (as the fi-geo://sources resource),
        plus 'setup': which tools are ready with the keys this connection has and how to
        enable the rest. Use it to answer 'what can I use?' or after MISSING_API_KEY.
        Offline; no API key required; never reveals key values.
        """
        try:
            request = ctx.request_context.request
        except ValueError:  # called outside an MCP request (in-process use, docs, tests)
            request = None
        return {**get_sources_data(), "setup": _connection_setup(request, cfg)}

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
            "Structured spatial brief for a Finnish location: coordinates, constraints, soil, "
            "forest, terrain, property and place names."
        ),
    )
    def site_spatial_brief_fi(location: str, radius_km: float = 1.0) -> str:
        """Build a step-by-step agent prompt for analyzing any location in Finland."""
        return prompts.site_spatial_brief(location, radius_km)

    @mcp.prompt(
        title="Plot Screening (Finland)",
        description=(
            "Desk screening of a plot for building or land use: protected areas, habitats, "
            "heritage, groundwater, flood zones, soil, terrain and property."
        ),
    )
    def plot_screening_fi(location: str, radius_m: float = 300) -> str:
        """Prompt for a plot screening around a place name or coordinates."""
        return prompts.plot_screening(location, radius_m)

    @mcp.prompt(
        title="Forest Check (Finland)",
        description=(
            "What grows at a place: stands, satellite forest estimates, key habitats, "
            "harvest notices and protected areas."
        ),
    )
    def forest_check_fi(location: str, radius_m: float = 500) -> str:
        """Prompt for a forest description around a place name or coordinates."""
        return prompts.forest_check(location, radius_m)

    @mcp.prompt(
        title="Flood and Soil Check (Finland)",
        description=(
            "Flood zones, groundwater areas, soil and peat, elevation and current ground "
            "conditions at a place."
        ),
    )
    def flood_soil_check_fi(location: str, radius_m: float = 300) -> str:
        """Prompt for a water and ground-conditions check."""
        return prompts.flood_soil_check(location, radius_m)

    @mcp.prompt(
        title="Property to Map (Finland)",
        description=(
            "Look up a property by ID (e.g. 49-452-2-1321), screen it and draw it on a map. "
            "Needs an NLS API key."
        ),
    )
    def property_map_fi(property_id: str) -> str:
        """Prompt that maps a property and its constraints."""
        return prompts.property_map(property_id)

    enabled = parse_toolsets(cfg.fi_geo_toolsets, strict=True)
    if enabled is not None:
        for tool in list(mcp._tool_manager.list_tools()):
            if tool.name not in enabled:
                mcp.remove_tool(tool.name)

    @mcp.custom_route("/health", methods=["GET"])
    async def health_check(_request: Request) -> JSONResponse:
        """Lightweight liveness probe for Docker/OCI reverse proxies."""
        return JSONResponse(
            {
                "status": "ok",
                "service": "fi-geo-mcp",
                "version": __version__,
            },
            status_code=200,
        )

    return mcp


def build_cli_parser() -> argparse.ArgumentParser:
    """Create CLI argument parser for the `fi-geo-mcp` entrypoint."""
    parser = argparse.ArgumentParser(
        prog="fi-geo-mcp",
        description="Finland Open-Data Spatial MCP Server (stdio and streamable-http).",
    )
    parser.add_argument(
        "--transport",
        choices=("stdio", "streamable-http"),
        default=None,
        help="MCP transport mode (overrides MCP_TRANSPORT; default: stdio).",
    )
    parser.add_argument(
        "--host",
        default=None,
        help="Bind host for streamable-http mode (overrides MCP_HOST; default: 127.0.0.1).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Bind port for streamable-http mode (overrides MCP_PORT; default: 8000).",
    )
    parser.add_argument(
        "--allow-env-key-fallback",
        action="store_true",
        default=None,
        help=(
            "In streamable-http mode, fall back to server NLS_API_KEY env var when "
            "X-NLS-API-Key header is omitted."
        ),
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help=(
            "Print which tools are ready with the keys in this environment, how to enable "
            "the rest, then exit. Never prints key values."
        ),
    )
    return parser


def environment_credentials(settings: Settings) -> dict[str, bool]:
    """Which credentials the server's own environment provides (stdio semantics)."""
    secret = settings.copernicus_client_secret
    return {
        "nls": settings.get_nls_api_key_value() is not None,
        "copernicus": bool((settings.copernicus_client_id or "").strip())
        and secret is not None
        and bool(secret.get_secret_value().strip()),
    }


def main(argv: list[str] | None = None) -> None:
    """CLI entrypoint supporting stdio (default) and stateless streamable-http transports."""
    args = build_cli_parser().parse_args(argv)
    base_settings = Settings()
    if args.check:
        report = setup_report(
            available=environment_credentials(base_settings),
            enabled_tools=parse_toolsets(base_settings.fi_geo_toolsets, strict=True),
        )
        sys.stdout.write(format_report(report))
        return
    updates: dict[str, object] = {}
    if args.transport is not None:
        updates["mcp_transport"] = args.transport
    if args.host is not None:
        updates["mcp_host"] = args.host
    if args.port is not None:
        updates["mcp_port"] = args.port
    if args.allow_env_key_fallback:
        updates["nls_allow_env_key_fallback"] = True
    settings = base_settings.model_copy(update=updates) if updates else base_settings
    server = create_server(settings)
    server.run(transport=settings.mcp_transport)


if __name__ == "__main__":
    main()
