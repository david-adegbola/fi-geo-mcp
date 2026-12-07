"""Finnish Heritage Agency (Museovirasto) protected cultural heritage WFS client."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from fi_geo_mcp.clients.base import BaseSpatialClient, extract_geometry_centroid
from fi_geo_mcp.clients.wfs import BBoxTM35FIN, fetch_wfs_features, lower_props, prop_str
from fi_geo_mcp.config import Settings
from fi_geo_mcp.schemas.heritage import HeritageCategory, HeritageSite

MUSEOVIRASTO_WFS_PATH = "/geoserver/rajapinta_suojellut/wfs"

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
    ) -> tuple[list[HeritageSite], bool]:
        wanted = set(categories) if categories else None
        layers = [entry for entry in MUSEOVIRASTO_LAYERS if wanted is None or entry[0] in wanted]
        results = await asyncio.gather(
            *(
                fetch_wfs_features(
                    self,
                    path=MUSEOVIRASTO_WFS_PATH,
                    layer=layer,
                    bbox_tm35fin=bbox_tm35fin,
                    limit=limit,
                    operation="museovirasto_heritage_sites",
                )
                for _, layer, _ in layers
            )
        )
        sites = [
            _parse_site(feature, category=category, geometry_kind=kind)
            for (category, _, kind), (features, _) in zip(layers, results, strict=True)
            for feature in features
        ]
        truncated = len(sites) > limit or any(layer_truncated for _, layer_truncated in results)
        return sites[:limit], truncated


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
