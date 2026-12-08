"""Finnish Heritage Agency (Museovirasto) protected cultural heritage WFS client."""

from __future__ import annotations

import asyncio
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import httpx

from fi_geo_mcp.area import SearchArea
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


@dataclass
class HeritageResult:
    """Sites chosen fairly across categories, with per-category counts and truncation."""

    sites: list[HeritageSite]
    truncated: bool
    warnings: list[str]
    matched_by_category: dict[str, int] = field(default_factory=dict)
    truncated_categories: list[HeritageCategory] = field(default_factory=list)


class MuseovirastoClient(BaseSpatialClient):
    """Async client for Museovirasto open protected-sites WFS 2.0.0 GeoJSON (no API key)."""

    def __init__(self, *, settings: Settings, http_client: httpx.AsyncClient) -> None:
        super().__init__(http_client=http_client, base_url=settings.museovirasto_base_url)

    async def query_heritage_sites(
        self,
        *,
        area: SearchArea,
        limit: int = 10,
        categories: list[HeritageCategory] | None = None,
    ) -> HeritageResult:
        """Query every layer; a failing layer is skipped with a warning.

        A site stored as both a point and an area is listed once. Within a category, sites
        are ordered nearest first for a circle search (register order otherwise), and the
        limit is filled round-robin across categories.
        """
        wanted = set(categories) if categories else None
        layers = [entry for entry in MUSEOVIRASTO_LAYERS if wanted is None or entry[0] in wanted]
        results = await asyncio.gather(
            *(self._fetch_layer(layer, area) for _, layer, _ in layers),
            return_exceptions=True,
        )
        merged: dict[HeritageCategory, dict[str, HeritageSite]] = {}
        server_truncated: set[HeritageCategory] = set()
        warnings: list[str] = []
        errors: list[FiGeoError] = []
        for (category, layer, kind), result in zip(layers, results, strict=True):
            if isinstance(result, FiGeoError):
                errors.append(result)
                warnings.append(f"Skipped layer {layer} ({category}): {result.message}")
                continue
            if isinstance(result, BaseException):
                raise result
            located, layer_truncated = result
            if layer_truncated:
                server_truncated.add(category)
            by_id = merged.setdefault(category, {})
            for feature, distance in located:
                site = _parse_site(feature, category=category, geometry_kind=kind)
                site.distance_m = distance
                _merge_site(by_id, site)
        if errors and len(errors) == len(layers):
            raise errors[0]

        per_category: dict[HeritageCategory, list[HeritageSite]] = {}
        for category, by_id in merged.items():
            sites = list(by_id.values())
            if area.is_circle:
                sites.sort(key=lambda site: site.distance_m if site.distance_m is not None else 0)
            per_category[category] = sites
        chosen = _round_robin(per_category, limit)
        returned = Counter(site.category for site in chosen)
        truncated_categories = [
            category
            for category in per_category.keys() | server_truncated
            if category in server_truncated
            or returned[category] < len(per_category.get(category, []))
        ]
        order = [category for category, _, _ in MUSEOVIRASTO_LAYERS]
        truncated_categories.sort(key=order.index)
        return HeritageResult(
            sites=chosen,
            truncated=bool(truncated_categories),
            warnings=warnings,
            matched_by_category={
                category: len(sites) for category, sites in per_category.items() if sites
            },
            truncated_categories=truncated_categories,
        )

    async def _fetch_layer(
        self, layer: str, area: SearchArea
    ) -> tuple[list[tuple[dict[str, Any], float | None]], bool]:
        candidates, server_truncated = await self._fetch_candidates(layer, area.bbox)
        located = [(f, *area.locate(f.get("geometry"))) for f in candidates]
        return [(f, distance) for f, inside, distance in located if inside], server_truncated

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


_KIND_RANK = {"area": 0, "line": 1, "point": 2}


def buffer_zone_note(sites: list[HeritageSite]) -> str | None:
    """A limitation line when World Heritage buffer zones are listed, else None."""
    names = list(dict.fromkeys(s.name for s in sites if s.buffer_zone))
    if not names:
        return None
    return (
        "World Heritage buffer zone (buffer_zone: true) for "
        + ", ".join(names)
        + ": the protected surroundings, not the site itself; its distance_m is to the "
        "buffer zone, and the site can be kilometres further away."
    )


def _merge_site(by_id: dict[str, HeritageSite], site: HeritageSite) -> None:
    """Add a site, merging it with an earlier record of the same register id.

    The World Heritage layers reuse one id for a site and its buffer zone (Suomenlinna:
    583) and for the separate parts of a serial site (Struve chain: 1187), so there the
    name and buffer flag are part of the key and those records stay separate.
    """
    key = site.site_id
    if site.category == "world_heritage":
        key = f"{key}:{site.name}:{'buffer' if site.buffer_zone else 'site'}"
    existing = by_id.get(key)
    if existing is None or site.site_id == "unknown":
        key = key if site.site_id != "unknown" else f"unknown-{len(by_id)}"
        site.geometry_kinds = [site.geometry_kind]
        by_id[key] = site
        return
    kinds = {*existing.geometry_kinds, site.geometry_kind}
    existing.geometry_kinds = sorted(kinds, key=_KIND_RANK.__getitem__)
    if _KIND_RANK[site.geometry_kind] < _KIND_RANK[existing.geometry_kind]:
        existing.geometry_kind = site.geometry_kind
        existing.centroid = site.centroid or existing.centroid
    distances = [d for d in (existing.distance_m, site.distance_m) if d is not None]
    existing.distance_m = min(distances) if distances else None
    for attr in ("site_type", "dating", "municipality", "register_url"):
        if getattr(existing, attr) is None:
            setattr(existing, attr, getattr(site, attr))


def _round_robin(
    per_category: dict[HeritageCategory, list[HeritageSite]], limit: int
) -> list[HeritageSite]:
    """Take one site from each category in turn until `limit` sites are chosen."""
    queues = [list(sites) for sites in per_category.values() if sites]
    chosen: list[HeritageSite] = []
    while queues and len(chosen) < limit:
        for queue in list(queues):
            if len(chosen) >= limit:
                break
            chosen.append(queue.pop(0))
            if not queue:
                queues.remove(queue)
    return chosen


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
    site_type = kind or prop_str(props, "aluetyyppi", "suojeluryhmä", "laji")
    return HeritageSite(
        site_id=site_id,
        name=prop_str(props, "kohdenimi", "rakennusnimi", "nimi") or site_id,
        category=category,
        site_type=site_type,
        buffer_zone=category == "world_heritage" and (site_type or "").lower().startswith("suoja"),
        dating=prop_str(props, "ajoitus"),
        municipality=prop_str(props, "kunta"),
        register_url=prop_str(props, "url"),
        geometry_kind=geometry_kind,  # type: ignore[arg-type]
        centroid=extract_geometry_centroid(feature.get("geometry"), crs="EPSG:3067"),
    )
