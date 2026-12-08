"""Per-call record of upstream requests, attached to networked tool results as `provenance`.

The base HTTP client appends one entry per upstream response to a context-local list that
the server opens around each tool call. Context variables follow `asyncio.gather` and
`asyncio.to_thread`, so concurrent layer queries inside one call land in the same list.
"""

from __future__ import annotations

from contextvars import ContextVar
from datetime import UTC, datetime

from fi_geo_mcp import __version__
from fi_geo_mcp.schemas.common import Provenance, UpstreamRequest

# Client operation name -> source id in the fi-geo://sources catalogue.
OPERATION_SOURCES: dict[str, str] = {
    "nls_geocode_search": "nls_geocoding_v2",
    "nls_reverse_geocode": "nls_geocoding_v2",
    "nls_geographic_names": "nls_geographic_names_v1",
    "nls_cadastral_parcels": "nls_cadastral_parcels_v3",
    "nls_elevation_wcs": "nls_elevation_model_2m_wcs",
    "metsakeskus_forest_stands": "metsakeskus_forest_stands_wfs",
    "metsakeskus_harvest_notices": "metsakeskus_forest_use_declarations_wfs",
    "metsakeskus_key_habitats": "metsakeskus_habitats_wfs",
    "museovirasto_heritage_sites": "museovirasto_protected_sites_wfs",
    "fmi_daily_observations": "fmi_open_data_wfs",
    "fmi_forecast": "fmi_open_data_wfs",
    "avoindata_dataset_search": "avoindata_ckan",
    "gtk_soil": "gtk_maapera_wfs",
    "gtk_soil_geometry": "gtk_maapera_wfs",
    "luke_mvmi_header": "luke_mvmi_2023_geotiff",
    "luke_mvmi_tile": "luke_mvmi_2023_geotiff",
    "copernicus_token": "copernicus_statistical_api",
    "copernicus_statistics": "copernicus_statistical_api",
    "syke_protected_areas": "syke_protected_sites_wfs",
    "syke_groundwater": "syke_groundwater_flood_wfs",
    "syke_flood_zone": "syke_groundwater_flood_wfs",
    "syke_flood_mapped": "syke_groundwater_flood_wfs",
    "syke_flood_risk_areas": "syke_groundwater_flood_wfs",
    "syke_watercourses": "syke_groundwater_flood_wfs",
}

_UPSTREAM_LOG: ContextVar[list[UpstreamRequest] | None] = ContextVar(
    "fi_geo_upstream_log", default=None
)


def start_log() -> tuple[list[UpstreamRequest], object]:
    """Open a fresh request log for the current call; returns (log, reset token)."""
    log: list[UpstreamRequest] = []
    return log, _UPSTREAM_LOG.set(log)


def end_log(token: object) -> None:
    _UPSTREAM_LOG.reset(token)  # type: ignore[arg-type]


def record_request(*, operation: str, method: str, url: str, status: int) -> None:
    """Add a request to the open log; identical requests (e.g. range reads) are counted."""
    log = _UPSTREAM_LOG.get()
    if log is None:
        return
    for entry in log:
        if (entry.operation, entry.method, entry.url, entry.status) == (
            operation,
            method,
            url,
            status,
        ):
            entry.count += 1
            return
    log.append(
        UpstreamRequest(
            source_id=OPERATION_SOURCES.get(operation),
            operation=operation,
            method=method,
            url=url,
            status=status,
        )
    )


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_provenance(
    log: list[UpstreamRequest], retrieved_at: str, *, detailed: bool = False
) -> Provenance:
    return Provenance(
        server_version=__version__,
        retrieved_at=retrieved_at,
        sources=sorted({e.source_id for e in log if e.source_id}),
        request_count=sum(e.count for e in log),
        requests=log if detailed else None,
    )
