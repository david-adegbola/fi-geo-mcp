"""National Land Survey of Finland (Maanmittauslaitos / NLS) Open Data API client."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import httpx

from fi_geo_mcp.clients.base import BaseSpatialClient
from fi_geo_mcp.config import Settings
from fi_geo_mcp.crs import to_dual_coordinate
from fi_geo_mcp.errors import MissingApiKeyError, UpstreamParseError
from fi_geo_mcp.schemas.geocoding import (
    GeocodeMatch,
    GeocodeSource,
    ReverseGeocodeMatch,
    SupportedLang,
)
from fi_geo_mcp.schemas.geographic_names import GeographicNameFeature, PlaceNameVariant

GEOCODING_SEARCH_PATH = "/geocoding/v2/pelias/search"
GEOCODING_REVERSE_PATH = "/geocoding/v2/pelias/reverse"
GEOGRAPHIC_NAMES_ITEMS_PATH = "/geographic-names/features/v1/collections/places/items"
CRS84_URI = "http://www.opengis.net/def/crs/OGC/1.3/CRS84"
EPSG3067_URI = "http://www.opengis.net/def/crs/EPSG/0/3067"
CADASTRAL_PARCELS_ITEMS_PATH = (
    "/kiinteisto-avoin/simple-features/v3/collections/PalstanSijaintitiedot/items"
)
ELEVATION_WCS_PATH = "/ortokuvat-ja-korkeusmallit/wcs/v2"
ELEVATION_COVERAGE_ID = "korkeusmalli_2m"
ELEVATION_NATIVE_CELL_M = 2
ELEVATION_NIL = -9999.0


@dataclass(frozen=True)
class AsciiGrid:
    """Elevation grid; rows[0] is the northernmost row."""

    ncols: int
    nrows: int
    xll: float
    yll: float
    cell: float
    rows: list[list[float | None]]


class NLSClient(BaseSpatialClient):
    """Async client for NLS geocoding, geographic names, cadastral parcels and elevation."""

    def __init__(self, *, settings: Settings, http_client: httpx.AsyncClient) -> None:
        api_key = settings.get_nls_api_key_value()
        super().__init__(
            http_client=http_client,
            base_url=settings.nls_base_url,
            secret_value=api_key,
        )
        self._api_key = api_key
        self._karttakuva_base_url = settings.nls_karttakuva_base_url.rstrip("/")

    def _require_auth(
        self,
        *,
        api_key_override: str | None = None,
        allow_env_fallback: bool = True,
    ) -> tuple[httpx.BasicAuth, str]:
        effective_key = (
            api_key_override.strip()
            if isinstance(api_key_override, str) and api_key_override.strip()
            else (self._api_key if allow_env_fallback else None)
        )
        if not effective_key:
            hint = (
                "Pass your free personal NLS API key in the 'X-NLS-API-Key' HTTP header "
                "(or set NLS_API_KEY in .env for local stdio mode)."
                if not allow_env_fallback
                else "Add your free personal key (from https://omatili.maanmittauslaitos.fi/) "
                "as NLS_API_KEY in the MCP client's server config or extension settings. "
                "Only the NLS tools need it; the other tools keep working."
            )
            raise MissingApiKeyError(f"NLS_API_KEY is not configured. {hint}")
        return httpx.BasicAuth(username=effective_key, password=""), effective_key

    async def geocode_search(
        self,
        *,
        query: str,
        limit: int = 5,
        lang: SupportedLang = "fi",
        sources: list[GeocodeSource] | None = None,
        region: str | None = None,
        bbox_wgs84: tuple[float, float, float, float] | None = None,
        near_wgs84: tuple[float, float] | None = None,
        api_key_override: str | None = None,
        allow_env_fallback: bool = True,
    ) -> list[GeocodeMatch]:
        auth, effective_key = self._require_auth(
            api_key_override=api_key_override,
            allow_env_fallback=allow_env_fallback,
        )
        params: dict[str, Any] = {
            "text": f"{query}, {region}" if region else query,
            "size": limit,
            "lang": lang,
            "crs": CRS84_URI,
        }
        if sources:
            params["sources"] = ",".join(sources)
        if bbox_wgs84 is not None:
            min_lon, min_lat, max_lon, max_lat = bbox_wgs84
            params.update(
                {
                    "boundary.rect.min_lon": min_lon,
                    "boundary.rect.min_lat": min_lat,
                    "boundary.rect.max_lon": max_lon,
                    "boundary.rect.max_lat": max_lat,
                }
            )
        if near_wgs84 is not None:
            near_lon, near_lat = near_wgs84
            params["focus.point.lon"] = near_lon
            params["focus.point.lat"] = near_lat

        payload = await self._get_json(
            GEOCODING_SEARCH_PATH,
            params=params,
            auth=auth,
            operation="nls_geocode_search",
            secret_value_override=effective_key,
        )
        features = _extract_features(payload, "nls_geocode_search")
        return [_parse_pelias_match(feat) for feat in features[:limit]]

    async def reverse_geocode(
        self,
        *,
        lon: float,
        lat: float,
        radius_km: float = 1.0,
        limit: int = 3,
        lang: SupportedLang = "fi",
        sources: list[GeocodeSource] | None = None,
        api_key_override: str | None = None,
        allow_env_fallback: bool = True,
    ) -> list[ReverseGeocodeMatch]:
        auth, effective_key = self._require_auth(
            api_key_override=api_key_override,
            allow_env_fallback=allow_env_fallback,
        )
        params: dict[str, Any] = {
            "point.lon": lon,
            "point.lat": lat,
            "boundary.circle.radius": radius_km,
            "size": limit,
            "lang": lang,
            "crs": CRS84_URI,
        }
        if sources:
            params["sources"] = ",".join(sources)

        payload = await self._get_json(
            GEOCODING_REVERSE_PATH,
            params=params,
            auth=auth,
            operation="nls_reverse_geocode",
            secret_value_override=effective_key,
        )
        features = _extract_features(payload, "nls_reverse_geocode")
        return [_parse_pelias_reverse_match(feat) for feat in features[:limit]]

    async def query_geographic_names(
        self,
        *,
        name: str | None = None,
        bbox_wgs84: tuple[float, float, float, float] | None = None,
        place_type: str | None = None,
        limit: int = 10,
        api_key_override: str | None = None,
        allow_env_fallback: bool = True,
    ) -> tuple[list[GeographicNameFeature], bool]:
        auth, effective_key = self._require_auth(
            api_key_override=api_key_override,
            allow_env_fallback=allow_env_fallback,
        )
        params: dict[str, Any] = {
            "f": "json",
            "limit": limit,
        }
        if name:
            params["name.spelling"] = name
        if bbox_wgs84 is not None:
            params["bbox"] = ",".join(f"{v:.6f}" for v in bbox_wgs84)
        if place_type:
            params["placeType"] = place_type

        payload = await self._get_json(
            GEOGRAPHIC_NAMES_ITEMS_PATH,
            params=params,
            auth=auth,
            operation="nls_geographic_names",
            secret_value_override=effective_key,
        )
        raw_features = _extract_features(payload, "nls_geographic_names")
        parsed = [_parse_geographic_name_feature(feat) for feat in raw_features[:limit]]

        links = payload.get("links") or []
        has_next_link = any(isinstance(link, dict) and link.get("rel") == "next" for link in links)
        number_matched = payload.get("numberMatched")
        exceeds_limit = (isinstance(number_matched, int) and number_matched > len(parsed)) or len(
            raw_features
        ) > limit
        truncated = has_next_link or exceeds_limit
        return parsed, truncated

    async def property_parcels(
        self,
        *,
        property_id: str | None = None,
        bbox_tm35fin: tuple[float, float, float, float] | None = None,
        limit: int,
        api_key_override: str | None = None,
        allow_env_fallback: bool = True,
    ) -> tuple[list[dict[str, Any]], bool, str | None]:
        """Cadastral parcels (palstat) by property ID or bbox, geometry in EPSG:3067.

        Returns (features, truncated, register date).
        """
        auth, effective_key = self._require_auth(
            api_key_override=api_key_override,
            allow_env_fallback=allow_env_fallback,
        )
        params: dict[str, Any] = {"f": "json", "limit": limit + 1, "crs": EPSG3067_URI}
        if property_id is not None:
            params["kiinteistotunnus"] = property_id
        if bbox_tm35fin is not None:
            params["bbox"] = ",".join(f"{v:.3f}" for v in bbox_tm35fin)
            params["bbox-crs"] = EPSG3067_URI
        payload = await self._get_json(
            CADASTRAL_PARCELS_ITEMS_PATH,
            params=params,
            auth=auth,
            operation="nls_cadastral_parcels",
            secret_value_override=effective_key,
        )
        features = _extract_features(payload, "nls_cadastral_parcels")
        meta = payload.get("meta")
        register_date = meta.get("rekisteritilannepvm") if isinstance(meta, dict) else None
        return (
            features[:limit],
            len(features) > limit,
            register_date if isinstance(register_date, str) else None,
        )

    async def elevation_grid(
        self,
        *,
        bbox_tm35fin: tuple[float, float, float, float],
        cell_size: int,
        api_key_override: str | None = None,
        allow_env_fallback: bool = True,
    ) -> AsciiGrid:
        """NLS 2 m elevation model (korkeusmalli_2m) for a bbox, at a power-of-two cell size."""
        auth, effective_key = self._require_auth(
            api_key_override=api_key_override,
            allow_env_fallback=allow_env_fallback,
        )
        min_e, min_n, max_e, max_n = bbox_tm35fin
        params: list[tuple[str, str]] = [
            ("service", "WCS"),
            ("request", "GetCoverage"),
            ("version", "2.0.1"),
            ("coverageId", ELEVATION_COVERAGE_ID),
            ("format", "text/plain"),
            ("subset", f"E({min_e:.0f},{max_e:.0f})"),
            ("subset", f"N({min_n:.0f},{max_n:.0f})"),
        ]
        if cell_size != ELEVATION_NATIVE_CELL_M:
            params.append(("scaleFactor", f"{ELEVATION_NATIVE_CELL_M / cell_size:g}"))
        body, _status = await self._request_bytes(
            "GET",
            f"{self._karttakuva_base_url}{ELEVATION_WCS_PATH}",
            params=params,
            auth=auth,
            operation="nls_elevation_wcs",
            secret_value_override=effective_key,
        )
        return parse_ascii_grid(body)


def parse_ascii_grid(body: bytes) -> AsciiGrid:
    """Parse an ESRI ASCII grid (rows north to south); nil values become None."""
    try:
        text = body.decode("ascii")
    except UnicodeDecodeError as exc:
        raise UpstreamParseError("Elevation response is not an ASCII grid.") from exc
    tokens = text.split()
    header: dict[str, float] = {}
    pos = 0
    while pos + 1 < len(tokens) and tokens[pos][:1].isalpha():
        try:
            header[tokens[pos].lower()] = float(tokens[pos + 1])
        except ValueError as exc:
            raise UpstreamParseError("Elevation response has an invalid grid header.") from exc
        pos += 2
    required = ("ncols", "nrows", "xllcorner", "yllcorner", "cellsize")
    if not all(k in header for k in required):
        raise UpstreamParseError("Elevation response is not an ASCII grid.")
    ncols, nrows = int(header["ncols"]), int(header["nrows"])
    nodata = header.get("nodata_value", ELEVATION_NIL)
    raw = tokens[pos:]
    if ncols <= 0 or nrows <= 0 or len(raw) != ncols * nrows:
        raise UpstreamParseError("Elevation grid size does not match its header.")
    values: list[float | None] = []
    for token in raw:
        try:
            v = float(token)
        except ValueError as exc:
            raise UpstreamParseError("Elevation grid contains a non-numeric value.") from exc
        values.append(None if v in (nodata, ELEVATION_NIL) or not math.isfinite(v) else v)
    return AsciiGrid(
        ncols=ncols,
        nrows=nrows,
        xll=header["xllcorner"],
        yll=header["yllcorner"],
        cell=header["cellsize"],
        rows=[values[r * ncols : (r + 1) * ncols] for r in range(nrows)],
    )


def _extract_features(payload: dict[str, Any], operation: str) -> list[dict[str, Any]]:
    features = payload.get("features")
    if not isinstance(features, list):
        raise UpstreamParseError(
            f"Upstream response for {operation} is missing a valid 'features' list."
        )
    return [f for f in features if isinstance(f, dict)]


def _extract_point_lon_lat(feature: dict[str, Any]) -> tuple[float, float]:
    geometry = feature.get("geometry")
    if not isinstance(geometry, dict):
        raise UpstreamParseError("Feature is missing 'geometry' object.")
    coords = geometry.get("coordinates")
    if (
        not isinstance(coords, list)
        or len(coords) < 2
        or not isinstance(coords[0], (int, float))
        or not isinstance(coords[1], (int, float))
    ):
        raise UpstreamParseError("Feature geometry has invalid Point coordinates.")
    return float(coords[0]), float(coords[1])


def _extract_pelias_name(raw_name: Any, fallback: str) -> str:
    """Normalize Pelias properties.name (string or NLS list of spelling dicts)."""
    if isinstance(raw_name, str) and raw_name.strip():
        return raw_name.strip()
    if isinstance(raw_name, list):
        for entry in raw_name:
            if isinstance(entry, dict) and entry.get("spelling"):
                return str(entry["spelling"])
    if isinstance(raw_name, dict) and raw_name.get("spelling"):
        return str(raw_name["spelling"])
    return fallback


def _parse_pelias_common(feature: dict[str, Any]) -> dict[str, Any]:
    lon, lat = _extract_point_lon_lat(feature)
    props = feature.get("properties")
    if not isinstance(props, dict):
        props = {}

    raw_label = props.get("label")
    label = str(raw_label) if isinstance(raw_label, str) and raw_label.strip() else ""
    name = _extract_pelias_name(props.get("name"), fallback=label or "Unknown")
    if not label:
        label = name
    municipality = props.get("localadmin") or props.get("municipality") or props.get("locality")
    region = props.get("region") or props.get("macroregion")
    source = str(props.get("source") or "nls")
    layer = str(props["layer"]) if props.get("layer") is not None else None
    confidence_raw = props.get("confidence")
    confidence = float(confidence_raw) if isinstance(confidence_raw, (int, float)) else None

    return {
        "label": label,
        "name": name,
        "municipality": str(municipality) if municipality is not None else None,
        "region": str(region) if region is not None else None,
        "source": source,
        "layer": layer,
        "confidence": confidence,
        "coordinates": to_dual_coordinate(lon, lat, "EPSG:4326"),
    }


def _parse_pelias_match(feature: dict[str, Any]) -> GeocodeMatch:
    return GeocodeMatch(**_parse_pelias_common(feature))


def _parse_pelias_reverse_match(feature: dict[str, Any]) -> ReverseGeocodeMatch:
    common = _parse_pelias_common(feature)
    props = feature.get("properties") if isinstance(feature.get("properties"), dict) else {}
    distance_raw = props.get("distance")
    # Pelias typically reports distance in kilometers; convert to meters when numeric.
    distance_m: float | None = None
    if isinstance(distance_raw, (int, float)):
        distance_m = round(float(distance_raw) * 1000.0, 1)
    return ReverseGeocodeMatch(**common, distance_m=distance_m)


def _parse_geographic_name_feature(feature: dict[str, Any]) -> GeographicNameFeature:
    lon, lat = _extract_point_lon_lat(feature)
    props = feature.get("properties") if isinstance(feature.get("properties"), dict) else {}

    place_id = str(feature.get("id") or props.get("placeId") or props.get("id") or "")
    names_raw = props.get("name") or props.get("names") or []
    variants: list[PlaceNameVariant] = []
    if isinstance(names_raw, list):
        for entry in names_raw:
            if isinstance(entry, dict) and entry.get("spelling"):
                variants.append(
                    PlaceNameVariant(
                        spelling=str(entry["spelling"]),
                        language=str(entry["language"]) if entry.get("language") else None,
                    )
                )
    elif isinstance(names_raw, dict) and names_raw.get("spelling"):
        variants.append(
            PlaceNameVariant(
                spelling=str(names_raw["spelling"]),
                language=str(names_raw["language"]) if names_raw.get("language") else None,
            )
        )
    elif props.get("spelling"):
        variants.append(
            PlaceNameVariant(
                spelling=str(props["spelling"]),
                language=str(props["language"]) if props.get("language") else None,
            )
        )

    elevation_raw = props.get("placeElevation") or props.get("elevation")
    elevation_m = float(elevation_raw) if isinstance(elevation_raw, (int, float)) else None

    return GeographicNameFeature(
        place_id=place_id,
        names=variants,
        place_type=str(props["placeType"]) if props.get("placeType") is not None else None,
        place_type_group=(
            str(props["placeTypeGroup"]) if props.get("placeTypeGroup") is not None else None
        ),
        municipality=(
            str(props["municipality"]) if props.get("municipality") is not None else None
        ),
        elevation_m=elevation_m,
        coordinates=to_dual_coordinate(lon, lat, "EPSG:4326"),
    )
