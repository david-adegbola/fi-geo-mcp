"""Configuration and stderr-only logging setup for fi-geo-mcp."""

from __future__ import annotations

import logging
import sys
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from fi_geo_mcp.errors import redact_secrets


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables (and optional .env)."""

    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    nls_api_key: SecretStr | None = Field(
        default=None,
        description="Personal NLS Open Data API key (OmaTili). Optional for offline CRS tools.",
    )
    copernicus_client_id: str | None = Field(
        default=None,
        description=(
            "Copernicus Data Space OAuth client ID for stdio use only. Over HTTP each caller "
            "sends X-Copernicus-Client-Id / X-Copernicus-Client-Secret; this is never shared."
        ),
    )
    copernicus_client_secret: SecretStr | None = Field(
        default=None, description="Copernicus Data Space OAuth client secret (stdio only)."
    )
    copernicus_token_url: str = Field(
        default=(
            "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/"
            "openid-connect/token"
        ),
        description="Copernicus Data Space OAuth token endpoint.",
    )
    copernicus_statistics_url: str = Field(
        default="https://sh.dataspace.copernicus.eu/api/v1/statistics",
        description="Copernicus Data Space Sentinel Hub Statistical API endpoint.",
    )
    nls_allow_env_key_fallback: bool = Field(
        default=False,
        description=(
            "In streamable-http mode, allow falling back to server NLS_API_KEY when "
            "X-NLS-API-Key header is omitted. Disabled by default to protect host quota."
        ),
    )
    nls_base_url: str = Field(
        default="https://avoin-paikkatieto.maanmittauslaitos.fi",
        description="Base URL for National Land Survey of Finland open APIs.",
    )
    nls_karttakuva_base_url: str = Field(
        default="https://avoin-karttakuva.maanmittauslaitos.fi",
        description="Base URL for NLS open raster services (elevation model WCS).",
    )
    metsakeskus_base_url: str = Field(
        default="https://avoin.metsakeskus.fi",
        description="Base URL for Finnish Forest Centre (Metsakeskus) open WFS APIs.",
    )
    avoindata_base_url: str = Field(
        default="https://avoindata.suomi.fi",
        description="Base URL for the avoindata.suomi.fi CKAN open data catalogue.",
    )
    gtk_base_url: str = Field(
        default="https://gtkdata.gtk.fi",
        description="Base URL for Geological Survey of Finland (GTK) open WFS services.",
    )
    luke_mvmi_base_url: str = Field(
        default="https://www.nic.funet.fi/index/geodata/luke/vmi/2023",
        description=(
            "Directory of the Luke Multi-source NFI 2023 GeoTIFFs ({theme}_vmi1x_1923.tif), "
            "read with HTTP Range requests."
        ),
    )
    fmi_base_url: str = Field(
        default="https://opendata.fmi.fi",
        description="Base URL for Finnish Meteorological Institute (FMI) open data WFS.",
    )
    museovirasto_base_url: str = Field(
        default="https://geoserver.museovirasto.fi",
        description="Base URL for Finnish Heritage Agency (Museovirasto) open WFS APIs.",
    )
    syke_base_url: str = Field(
        default="https://paikkatiedot.ymparisto.fi",
        description="Base URL for Finnish Environment Institute (SYKE) open WFS APIs.",
    )
    nls_timeout_seconds: float = Field(
        default=15.0,
        gt=0.0,
        le=120.0,
        description="Read timeout in seconds for upstream NLS HTTP requests.",
    )
    mcp_transport: Literal["stdio", "streamable-http"] = Field(
        default="stdio",
        description="MCP transport mode.",
    )
    mcp_host: str = Field(
        default="127.0.0.1",
        description=(
            "Bind host for streamable-http. Loopback by default; the Docker images set "
            "0.0.0.0 so the published port is reachable."
        ),
    )
    mcp_port: int = Field(
        default=8000, ge=1, le=65535, description="Bind port for streamable-http."
    )
    mcp_allowed_hosts: list[str] = Field(
        default_factory=lambda: ["localhost:8000", "127.0.0.1:8000"],
        description="Allowed HTTP Host header values for DNS-rebinding protection.",
    )
    mcp_allowed_origins: list[str] = Field(
        default_factory=list,
        description="Allowed HTTP Origin header values for streamable-http.",
    )
    fi_geo_toolsets: str | None = Field(
        default=None,
        description=(
            "Comma-separated toolsets to expose (core is always on): forest, environment, "
            "property, analysis, or all. Unset exposes every tool."
        ),
    )
    mcp_auth_required: bool = Field(
        default=False,
        description="Require an Auth0 bearer token for Streamable HTTP requests.",
    )
    auth0_issuer_url: str | None = Field(
        default=None,
        description="Auth0 tenant issuer URL, including https:// and trailing slash.",
    )
    auth0_audience: str | None = Field(
        default=None,
        description="Auth0 API identifier expected in access-token audience claims.",
    )
    mcp_resource_url: str = Field(
        default="https://fi-geo.dmadegbola.me/mcp",
        description="Public URL advertised for the MCP protected resource.",
    )
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(
        default="INFO",
        description="Log level routed strictly to sys.stderr.",
    )

    def get_nls_api_key_value(self) -> str | None:
        """Return the raw API key string if non-empty, else None."""
        if self.nls_api_key is None:
            return None
        val = self.nls_api_key.get_secret_value().strip()
        # An MCP Bundle host may pass an unset optional setting through as its literal
        # "${user_config.nls_api_key}" placeholder; treat that as no key.
        if not val or (val.startswith("${") and val.endswith("}")):
            return None
        return val


class SecretRedactingFilter(logging.Filter):
    """Logging filter that redacts API keys and Basic Auth headers before emission."""

    def __init__(self, secret_value: str | None = None) -> None:
        super().__init__()
        self._secret_value = secret_value

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg, self._secret_value)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v, self._secret_value) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(a, self._secret_value) if isinstance(a, str) else a
                    for a in record.args
                )
        return True


def configure_logging(settings: Settings) -> logging.Logger:
    """Configure root/package logging strictly to sys.stderr with secret redaction."""
    logger = logging.getLogger("fi_geo_mcp")
    logger.setLevel(getattr(logging, settings.log_level))
    logger.propagate = False

    for handler in list(logger.handlers):
        logger.removeHandler(handler)

    handler = logging.StreamHandler(stream=sys.stderr)
    formatter = logging.Formatter(
        fmt="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )
    handler.setFormatter(formatter)
    handler.addFilter(SecretRedactingFilter(settings.get_nls_api_key_value()))
    logger.addHandler(handler)
    return logger
