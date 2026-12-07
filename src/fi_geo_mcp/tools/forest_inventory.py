"""Handler for get_forest_inventory_fi (Luke MS-NFI 2023 rasters)."""

from __future__ import annotations

import asyncio
from collections import Counter

from fi_geo_mcp.clients.luke import NODATA_NO_IMAGE, LukeMvmiClient
from fi_geo_mcp.crs import assert_within_finland_point, to_dual_coordinate, transform_point
from fi_geo_mcp.errors import FiGeoError, ToolErrorResponse
from fi_geo_mcp.schemas.forest_inventory import (
    MVMI_PIXEL_SIZE_M,
    ClassEstimate,
    DominantSpecies,
    GetForestInventoryInput,
    GetForestInventoryOutput,
    InventoryStatus,
    StandEstimates,
    VolumeEstimates,
)
from fi_geo_mcp.tools._common import parse_input

LAND_CLASSES = {1: "forest land", 2: "poorly productive forest land", 3: "unproductive land"}
FRA_CLASSES = {
    1: "forest",
    2: "other wooded land",
    3: "other land",
    4: "other land with tree cover",
}
SITE_MAIN_CLASSES = {1: "mineral soil", 2: "spruce mire", 3: "pine mire", 4: "treeless peatland"}
MINERAL_FERTILITY = {
    1: "herb-rich",
    2: "herb-rich heath",
    3: "mesic",
    4: "sub-xeric",
    5: "xeric",
    6: "barren",
    7: "rocky or sandy soil, or alluvial land",
    8: "summit or fjeld with single conifers",
    9: "mountain birch fjeld",
    10: "open fjeld",
}
PEAT_FERTILITY = {
    1: "eutrophic mire",
    2: "mesotrophic mire",
    3: "meso-oligotrophic mire",
    4: "oligotrophic mire",
    5: "oligo-ombotrophic mire",
    6: "Sphagnum fuscum mire",
}
CLASS_THEMES = ("maaluokka", "fra_luokka", "paatyyppi", "kasvupaikka")
# theme -> divisor converting the stored integer to the published unit
CONTINUOUS_THEMES = {
    "ika": 1,
    "keskipituus": 10,  # dm -> m
    "keskilapimitta": 1,
    "ppa": 1,
    "latvuspeitto": 1,
    "tilavuus": 1,
    "manty": 1,
    "kuusi": 1,
    "koivu": 1,
    "muulp": 1,
}
THEMES = CLASS_THEMES + tuple(CONTINUOUS_THEMES)


def _valid(values: list[int]) -> list[int]:
    return [v for v in values if v < NODATA_NO_IMAGE]


def _mean(values: list[int], divisor: int) -> float | None:
    valid = _valid(values)
    return round(sum(valid) / len(valid) / divisor, 1) if valid else None


def _majority(values: list[int], labels: dict[int, str]) -> ClassEstimate | None:
    valid = [v for v in _valid(values) if v in labels]
    if not valid:
        return None
    code, n = Counter(valid).most_common(1)[0]
    return ClassEstimate(code=code, label=labels[code], share=round(n / len(valid), 2))


def _status(values: list[int]) -> InventoryStatus:
    if _valid(values):
        return "forestry_land"
    if NODATA_NO_IMAGE in values:
        return "no_satellite_cover"
    return "outside_forestry_land"


async def handle_get_forest_inventory_fi(
    payload: GetForestInventoryInput | dict,
    *,
    client: LukeMvmiClient,
) -> GetForestInventoryOutput | ToolErrorResponse:
    """Sample the MS-NFI 2023 rasters in a small window around a point in Finland."""
    req = parse_input(GetForestInventoryInput, payload)
    if isinstance(req, ToolErrorResponse):
        return req
    try:
        assert_within_finland_point(req.x, req.y, req.crs)
        easting, northing = transform_point(req.x, req.y, req.crs, "EPSG:3067")
        windows = await asyncio.gather(
            *(client.sample_window(t, easting, northing, req.window_pixels) for t in THEMES)
        )
    except FiGeoError as exc:
        return exc.to_response()
    raw = dict(zip(THEMES, windows, strict=True))
    status = _status(raw["maaluokka"])
    v = {t: _mean(raw[t], d) for t, d in CONTINUOUS_THEMES.items()}
    volume = VolumeEstimates(
        total=v["tilavuus"],
        pine=v["manty"],
        spruce=v["kuusi"],
        birch=v["koivu"],
        other_broadleaved=v["muulp"],
    )
    species: dict[DominantSpecies, float | None] = {
        "pine": volume.pine,
        "spruce": volume.spruce,
        "birch": volume.birch,
        "other_broadleaved": volume.other_broadleaved,
    }
    dominant = max(species, key=lambda k: species[k] or 0.0)
    site_main = _majority(raw["paatyyppi"], SITE_MAIN_CLASSES)
    fertility_labels = (
        PEAT_FERTILITY if site_main is not None and site_main.code > 1 else MINERAL_FERTILITY
    )
    notes = [
        "Satellite-based MS-NFI estimates for 2023, averaged over valid pixels in the window. "
        "Per-pixel errors are large (e.g. about 50-90 m3/ha for total volume); use them as "
        "indicative values and check against stand data (query_forest_stands_fi) or field "
        "measurement before decisions.",
    ]
    if status == "outside_forestry_land":
        notes.append(
            "No forest estimates here: the window is fields, built-up land, water, "
            "unproductive land or outside Finland."
        )
    elif status == "no_satellite_cover":
        notes.append("Forestry land, but no usable satellite image covered it in 2023.")
    valid_pixels = len(_valid(raw["tilavuus"]))
    return GetForestInventoryOutput(
        query_coordinates=to_dual_coordinate(req.x, req.y, req.crs),
        window_pixels=req.window_pixels,
        window_size_m=req.window_pixels * MVMI_PIXEL_SIZE_M,
        status=status,
        valid_pixels=valid_pixels,
        land_class=_majority(raw["maaluokka"], LAND_CLASSES),
        fra_class=_majority(raw["fra_luokka"], FRA_CLASSES),
        site_main_class=site_main,
        site_fertility_class=_majority(raw["kasvupaikka"], fertility_labels),
        stand=StandEstimates(
            age_years=v["ika"],
            mean_height_m=v["keskipituus"],
            mean_diameter_cm=v["keskilapimitta"],
            basal_area_m2_ha=v["ppa"],
            canopy_cover_pct=v["latvuspeitto"],
        ),
        volume_m3_ha=volume,
        dominant_species=dominant if (species[dominant] or 0.0) > 0 else None,
        notes=notes,
    )
