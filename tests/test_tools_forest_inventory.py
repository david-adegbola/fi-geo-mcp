"""Mocked tests for get_forest_inventory_fi (Luke MS-NFI GeoTIFF range reads). Never live."""

from __future__ import annotations

import re
import struct
from collections.abc import Callable

import httpx
import pytest
import respx

from fi_geo_mcp.clients.luke import LukeMvmiClient, lzw_decode, parse_geotiff_header
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import ToolErrorResponse, UpstreamParseError
from fi_geo_mcp.schemas.forest_inventory import GetForestInventoryOutput
from fi_geo_mcp.tools.forest_inventory import THEMES, handle_get_forest_inventory_fi

CFG = Settings(_env_file=None)
BASE = CFG.luke_mvmi_base_url
ORIGIN_X, ORIGIN_Y, PIXEL, TILE = 400_000.0, 7_000_000.0, 16.0, 16
WIDTH, HEIGHT = 2 * TILE, TILE  # two tiles side by side
# Centre of row 5, column 15: the last column of tile 0, so a 3x3 window spans both tiles.
POINT = {"x": ORIGIN_X + 15 * PIXEL + 8, "y": ORIGIN_Y - 5 * PIXEL - 8, "crs": "EPSG:3067"}

FOREST = {
    "maaluokka": 1,
    "fra_luokka": 1,
    "paatyyppi": 1,
    "kasvupaikka": 3,
    "ika": 80,
    "keskipituus": 176,
    "keskilapimitta": 22,
    "ppa": 20,
    "latvuspeitto": 55,
    "tilavuus": 150,
    "manty": 60,
    "kuusi": 40,
    "koivu": 30,
    "muulp": 20,
}


def _lzw_literals(data: bytes) -> bytes:
    """Valid TIFF LZW using only literal codes, with a clear code often enough to stay 9-bit."""
    codes: list[int] = []
    for i, byte in enumerate(data):
        if i % 200 == 0:
            codes.append(256)
        codes.append(byte)
    codes.append(257)
    bits = "".join(f"{c:09b}" for c in codes)
    bits += "0" * (-len(bits) % 8)
    return int(bits, 2).to_bytes(len(bits) // 8, "big")


def _geotiff(value: Callable[[int, int], int]) -> bytes:
    """A tiny tiled 16-bit LZW GeoTIFF with the MS-NFI layout."""
    tiles = []
    for tile_col in range(WIDTH // TILE):
        raw = b"".join(
            struct.pack("<H", value(r, tile_col * TILE + c))
            for r in range(TILE)
            for c in range(TILE)
        )
        tiles.append(_lzw_literals(raw))
    n_tiles = len(tiles)
    entries = 15
    ifd_size = 2 + 12 * entries + 4
    extra = 8 + ifd_size
    offsets_at, counts_at = extra, extra + 4 * n_tiles
    scale_at = counts_at + 4 * n_tiles
    tie_at = scale_at + 24
    data_at = tie_at + 48
    tile_offsets, pos = [], data_at
    for t in tiles:
        tile_offsets.append(pos)
        pos += len(t)
    short, long_, double = 3, 4, 12

    def entry(tag: int, typ: int, count: int, value: int) -> bytes:
        if typ == short and count == 1:
            return struct.pack("<HHIHH", tag, typ, count, value, 0)
        return struct.pack("<HHII", tag, typ, count, value)

    ifd = (
        struct.pack("<H", entries)
        + b"".join(
            [
                entry(256, long_, 1, WIDTH),
                entry(257, long_, 1, HEIGHT),
                entry(258, short, 1, 16),
                entry(259, short, 1, 5),
                entry(262, short, 1, 1),
                entry(277, short, 1, 1),
                entry(284, short, 1, 1),
                entry(317, short, 1, 1),
                entry(322, short, 1, TILE),
                entry(323, short, 1, TILE),
                entry(324, long_, n_tiles, offsets_at),
                entry(325, long_, n_tiles, counts_at),
                entry(339, short, 1, 1),
                entry(33550, double, 3, scale_at),
                entry(33922, double, 6, tie_at),
            ]
        )
        + struct.pack("<I", 0)
    )
    return (
        b"II*\x00"
        + struct.pack("<I", 8)
        + ifd
        + struct.pack(f"<{n_tiles}I", *tile_offsets)
        + struct.pack(f"<{n_tiles}I", *(len(t) for t in tiles))
        + struct.pack("<3d", PIXEL, PIXEL, 0.0)
        + struct.pack("<6d", 0.0, 0.0, 0.0, ORIGIN_X, ORIGIN_Y, 0.0)
        + b"".join(tiles)
    )


def _mock_files(respx_mock: respx.MockRouter, files: dict[str, bytes]) -> respx.Route:
    def serve(request: httpx.Request) -> httpx.Response:
        theme = re.search(r"/([a-z_]+)_vmi1x_1923\.tif$", request.url.path).group(1)
        start, end = map(int, re.fullmatch(r"bytes=(\d+)-(\d+)", request.headers["Range"]).groups())
        body = files[theme][start : end + 1]
        return httpx.Response(206, content=body, headers={"Content-Type": "image/tiff"})

    return respx_mock.get(url__startswith=BASE).mock(side_effect=serve)


def test_lzw_decode_handles_dictionary_codes() -> None:
    # clear, 'A', 'B', 258 ('AB'), 260 (KwKwK case: 'ABA'), EOI
    bits = "".join(f"{c:09b}" for c in (256, 65, 66, 258, 260, 257))
    bits += "0" * (-len(bits) % 8)
    data = int(bits, 2).to_bytes(len(bits) // 8, "big")
    assert lzw_decode(data, 7) == b"ABABABA"
    with pytest.raises(UpstreamParseError):
        lzw_decode(data, 8)


def test_header_rejects_unsupported_layouts() -> None:
    tiff = bytearray(_geotiff(lambda r, c: 1))
    assert parse_geotiff_header(bytes(tiff)).tiles_across == 2
    with pytest.raises(UpstreamParseError):
        parse_geotiff_header(b"MM\x00*" + bytes(tiff[4:]))
    compression_entry = 10 + 3 * 12 + 8  # value of tag 259
    tiff[compression_entry] = 1
    with pytest.raises(UpstreamParseError, match="LZW"):
        parse_geotiff_header(bytes(tiff))


async def test_forest_point_averages_valid_pixels_across_tiles(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    files = {t: _geotiff(lambda r, c, v=FOREST[t]: v) for t in THEMES}
    # Total volume has no estimate in tile 1 (column 16+): only 6 of 9 window pixels are valid.
    files["tilavuus"] = _geotiff(lambda r, c: 150 if c < TILE else 32767)
    route = _mock_files(respx_mock, files)
    client = LukeMvmiClient(settings=CFG, http_client=http_client)

    result = await handle_get_forest_inventory_fi(POINT, client=client)

    assert isinstance(result, GetForestInventoryOutput)
    assert result.status == "forestry_land"
    assert result.window_size_m == 48
    assert result.valid_pixels == 6
    assert result.land_class.label == "forest land"
    assert result.site_main_class.label == "mineral soil"
    assert result.site_fertility_class.label == "mesic"
    assert result.stand.mean_height_m == 17.6
    assert result.stand.age_years == 80
    assert result.volume_m3_ha.total == 150
    assert result.volume_m3_ha.pine == 60
    assert result.dominant_species == "pine"
    assert "Natural Resources Institute Finland" in result.attribution
    # Per theme: one header read and one read per tile touched by the window.
    assert route.call_count == len(THEMES) * 3

    await handle_get_forest_inventory_fi({**POINT, "window_pixels": 1}, client=client)
    assert route.call_count == len(THEMES) * 4  # header cached; one tile each


async def test_peatland_uses_mire_fertility_labels(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    files = {t: _geotiff(lambda r, c, v=FOREST[t]: v) for t in THEMES}
    files["paatyyppi"] = _geotiff(lambda r, c: 3)
    _mock_files(respx_mock, files)
    client = LukeMvmiClient(settings=CFG, http_client=http_client)

    result = await handle_get_forest_inventory_fi(POINT, client=client)

    assert result.site_main_class.label == "pine mire"
    assert result.site_fertility_class.label == "meso-oligotrophic mire"


async def test_outside_forestry_land_has_no_estimates(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    _mock_files(respx_mock, {t: _geotiff(lambda r, c: 32767) for t in THEMES})
    client = LukeMvmiClient(settings=CFG, http_client=http_client)

    result = await handle_get_forest_inventory_fi(POINT, client=client)

    assert result.status == "outside_forestry_land"
    assert result.valid_pixels == 0
    assert result.volume_m3_ha.total is None
    assert result.land_class is None
    assert result.dominant_species is None


async def test_ignored_range_request_is_an_error(
    http_client: httpx.AsyncClient, respx_mock: respx.MockRouter
) -> None:
    respx_mock.get(url__startswith=BASE).mock(return_value=httpx.Response(200, content=b"II*"))
    client = LukeMvmiClient(settings=CFG, http_client=http_client)

    result = await handle_get_forest_inventory_fi(POINT, client=client)

    assert isinstance(result, ToolErrorResponse)
    assert "Range" in result.message


async def test_point_outside_finland_is_rejected(http_client: httpx.AsyncClient) -> None:
    client = LukeMvmiClient(settings=CFG, http_client=http_client)
    result = await handle_get_forest_inventory_fi({"x": 13.4, "y": 52.5}, client=client)
    assert isinstance(result, ToolErrorResponse)
