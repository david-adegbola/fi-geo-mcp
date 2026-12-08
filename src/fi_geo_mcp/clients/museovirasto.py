"""Finnish Heritage Agency (Museovirasto) protected cultural heritage WFS client."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
from shapely.geometry import box, shape

from fi_geo_mcp.clients.base import BaseSpatialClient, extract_geometry_centroid
from fi_geo_mcp.clients.wfs import BBoxTM35FIN, fetch_wfs_features, lower_props, prop_str
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import FiGeoError, UpstreamHttpError
from fi_geo_mcp.schemas.heritage import HeritageCategory, HeritageSite

MUSEOVIRASTO_WFS_PATH = "/geoserver/rajapinta_suojellut/wfs"
# The server's bbox filter is unreliable: depending on `count` it returns features well
# outside the bbox (seen 4-15 km away) and hides others. Ask for this many candidates per
# layer and keep only features whose geometry really intersects the bbox.
_CANDIDATES_PER_LAYER = 200

# (category, layer, geometry kind)
MUSEOVIRASTO_LAYERS: tuple[tuple[HeritageCategory, str, str], ...] = (
    ("ancient_monument", "rajapinta_suojellut:muinaisjaannos_alue", "area"),
    ("ancient_monument", "rajapinta_suojellut:muinaisjaannos_piste", "point"),
    ("other_heritage_site", "rajapinta_suojellut:muu_kulttuuriperintokohde_alue", "area"),
    ("other_heritage_site", "rajapinta_suojellut:muu_kulttuuriperintokohde_piste", "point"),
    ("built_heritage_rky", "rajapinta_suojellut:rky_alue", "area"),
    ("built_heritage_rky", "rajapinta_suojellut:rky_viiva", "line"),
    ("built_heritage_rky", "rajapinta_suojellut:rky_piste", "point"),
    ("protected_building", "rajapinta_suojellut:suojellut_rakennukset_alue", "area"),
    ("protected_building", "rajapinta_suojellut:suojellut_rakennukset_piste", "point"),
    ("world_heritage", "rajapinta_suojellut:maailmanperinto_alue", "area"),
    ("world_heritage", "rajapinta_suojellut:maailmanperinto_piste", "point"),
)


class MuseovirastoClient(BaseSpatialClient):
    """Async client for Museovirasto open protected-sites WFS 2.0.0 GeoJSON (no API key)."""

    def __init__(self, *, settings: Settings, http_client: httpx.AsyncClient) -> None:
        super().__init__(http_client=http_client, base_url=settings.museovirasto_base_url)

    async def query_heritage_sites(
        self,
        *,
        bbox_tm35fin: BBoxTM35FIN,
        limit: int = 10,
        categories: list[HeritageCategory] | None = None,
    ) -> tuple[list[HeritageSite], bool, list[str]]:
        """Return (sites, truncated, warnings); a failing layer is skipped with a warning."""
        wanted = set(categories) if categories else None
        layers = [entry for entry in MUSEOVIRASTO_LAYERS if wanted is None or entry[0] in wanted]
        results = await asyncio.gather(
            *(self._fetch_layer(layer, bbox_tm35fin, limit) for _, layer, _ in layers),
            return_exceptions=True,
        )
        sites: list[HeritageSite] = []
        warnings: list[str] = []
        truncated = False
        errors: list[FiGeoError] = []
        for (category, layer, kind), result in zip(layers, results, strict=True):
            if isinstance(result, FiGeoError):
                errors.append(result)
                warnings.append(f"Skipped layer {layer} ({category}): {result.message}")
                continue
            if isinstance(result, BaseException):
                raise result
            features, layer_truncated = result
            truncated = truncated or layer_truncated
            sites.extend(
                _parse_site(feature, category=category, geometry_kind=kind) for feature in features
            )
        if errors and len(errors) == len(layers):
            raise errors[0]
        return sites[:limit], truncated or len(sites) > limit, warnings

    async def _fetch_layer(
        self, layer: str, bbox_tm35fin: BBoxTM35FIN, limit: int
    ) -> tuple[list[dict[str, Any]], bool]:
        candidates, server_truncated = await self._fetch_candidates(layer, bbox_tm35fin)
        inside = [f for f in candidates if _intersects_bbox(f, bbox_tm35fin)]
        return inside[:limit], len(inside) > limit or server_truncated

    async def _fetch_candidates(
        self, layer: str, bbox_tm35fin: BBoxTM35FIN
    ) -> tuple[list[dict[str, Any]], bool]:
        try:
            return await fetch_wfs_features(
                self,
                path=MUSEOVIRASTO_WFS_PATH,
                layer=layer,
                bbox_tm35fin=bbox_tm35fin,
                limit=_CANDIDATES_PER_LAYER,
                operation="museovirasto_heritage_sites",
            )
        except UpstreamHttpError as exc:
            # The server's SQL backend fails on some invalid polygons when `count` and `bbox`
            # are combined (HTTP 400, "use MakeValid"); the same query without `count` works.
            if (exc.details or {}).get("upstream_status") != 400:
                raise
            return await fetch_wfs_features(
                self,
                path=MUSEOVIRASTO_WFS_PATH,
                layer=layer,
                bbox_tm35fin=bbox_tm35fin,
                limit=_CANDIDATES_PER_LAYER,
                operation="museovirasto_heritage_sites",
                send_count=False,
            )


def _intersects_bbox(feature: dict[str, Any], bbox_tm35fin: BBoxTM35FIN) -> bool:
    """True if the feature's EPSG:3067 geometry intersects the bbox (kept if unreadable)."""
    geometry = feature.get("geometry")
    if not geometry:
        return True
    try:
        return bool(shape(geometry).intersects(box(*bbox_tm35fin)))
    except (ValueError, TypeError, AttributeError, KeyError, IndexError):
        return True


def _parse_site(
    feature: dict[str, Any], *, category: HeritageCategory, geometry_kind: str
) -> HeritageSite:
    props = lower_props(feature)
    site_id = prop_str(props, "mjtunnus", "kohdeid", "rakennusid", "id", "objectid") or str(
        feature.get("id") or "unknown"
    )
    kind = prop_str(props, "tyyppi")
    subtype = prop_str(props, "alatyyppi")
    if kind and subtype and subtype != "ei määritelty":
        kind = f"{kind}: {subtype}"
    return HeritageSite(
        site_id=site_id,
        name=prop_str(props, "kohdenimi", "rakennusnimi", "nimi") or site_id,
        category=category,
        site_type=kind or prop_str(props, "aluetyyppi", "suojeluryhmä", "laji"),
        dating=prop_str(props, "ajoitus"),
        municipality=prop_str(props, "kunta"),
        register_url=prop_str(props, "url"),
        geometry_kind=geometry_kind,  # type: ignore[arg-type]
        centroid=extract_geometry_centroid(feature.get("geometry"), crs="EPSG:3067"),
    )
