"""Luke Multi-source National Forest Inventory (MS-NFI 2023) raster client.

The nationwide maps are single tiled GeoTIFFs (about 1.9 GB each) served with HTTP Range
support. Only the header (cached per theme, it never changes) and the 512 x 512 tiles that
cover the requested pixels are fetched, so no raster library is needed: the tiles are
16-bit LZW-compressed without a predictor, decoded here in pure Python.
"""

from __future__ import annotations

import asyncio
import math
import struct
from dataclasses import dataclass

import httpx

from fi_geo_mcp.clients.base import BaseSpatialClient
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import UpstreamParseError

HEADER_BYTES = 128 * 1024
MAX_TILE_BYTES = 2 * 1024 * 1024
NODATA_NO_IMAGE = 32766  # forestry land without satellite image cover
NODATA_OUTSIDE = 32767  # outside forestry land, unproductive land or outside Finland

_TAG_TYPES = {1: ("B", 1), 3: ("H", 2), 4: ("I", 4), 12: ("d", 8)}
_LZW_CLEAR = 256
_LZW_EOI = 257


@dataclass(frozen=True)
class TiledGeoTiff:
    width: int
    height: int
    tile_width: int
    tile_height: int
    origin_x: float
    origin_y: float
    pixel_size: float
    tile_offsets: tuple[int, ...]
    tile_byte_counts: tuple[int, ...]

    @property
    def tiles_across(self) -> int:
        return math.ceil(self.width / self.tile_width)


def parse_geotiff_header(data: bytes) -> TiledGeoTiff:
    """Parse the first IFD of a little-endian, tiled, 16-bit, LZW, north-up GeoTIFF."""

    def fail(reason: str) -> UpstreamParseError:
        return UpstreamParseError(f"Unsupported MS-NFI GeoTIFF layout: {reason}.")

    if len(data) < 8 or data[:4] != b"II*\x00":
        raise fail("not a little-endian classic TIFF")
    (ifd,) = struct.unpack_from("<I", data, 4)
    if ifd + 2 > len(data):
        raise fail("first IFD outside the header range")
    (count,) = struct.unpack_from("<H", data, ifd)
    if ifd + 2 + 12 * count > len(data):
        raise fail("first IFD outside the header range")
    tags: dict[int, tuple[float | int, ...]] = {}
    for i in range(count):
        tag, typ, n, raw = struct.unpack_from("<HHI4s", data, ifd + 2 + 12 * i)
        if typ not in _TAG_TYPES:
            continue
        fmt, size = _TAG_TYPES[typ]
        if n * size <= 4:
            values = struct.unpack_from(f"<{n}{fmt}", raw)
        else:
            (offset,) = struct.unpack_from("<I", raw)
            if offset + n * size > len(data):
                raise fail(f"tag {tag} outside the header range")
            values = struct.unpack_from(f"<{n}{fmt}", data, offset)
        tags[tag] = values

    def one(tag: int, default: int | None = None) -> int:
        values = tags.get(tag)
        if not values:
            if default is None:
                raise fail(f"missing tag {tag}")
            return default
        return int(values[0])

    if one(258) != 16 or one(277, 1) != 1 or one(339, 1) != 1:
        raise fail("expected one unsigned 16-bit band")
    if one(259) != 5 or one(317, 1) != 1:
        raise fail("expected LZW compression without a predictor")
    scale, tiepoint = tags.get(33550), tags.get(33922)
    if not scale or not tiepoint or len(tiepoint) < 6 or scale[0] != scale[1]:
        raise fail("missing or non-square georeferencing")
    if tiepoint[0] != 0 or tiepoint[1] != 0:
        raise fail("tiepoint not at the raster origin")
    offsets, counts = tags.get(324), tags.get(325)
    header = TiledGeoTiff(
        width=one(256),
        height=one(257),
        tile_width=one(322),
        tile_height=one(323),
        origin_x=float(tiepoint[3]),
        origin_y=float(tiepoint[4]),
        pixel_size=float(scale[0]),
        tile_offsets=tuple(int(v) for v in offsets or ()),
        tile_byte_counts=tuple(int(v) for v in counts or ()),
    )
    tiles = header.tiles_across * math.ceil(header.height / header.tile_height)
    if len(header.tile_offsets) != tiles or len(header.tile_byte_counts) != tiles:
        raise fail("tile offset table does not match the raster size")
    return header


def lzw_decode(data: bytes, need: int) -> bytes:
    """Decode TIFF LZW (MSB-first, early code-width change) until `need` bytes are produced."""
    table: list[bytes] = [bytes([i]) for i in range(256)] + [b"", b""]
    out = bytearray()
    bit_pos = 0
    n_bits = 9
    total_bits = len(data) * 8
    prev: bytes | None = None
    while len(out) < need and bit_pos + n_bits <= total_bits:
        byte = bit_pos >> 3
        chunk = int.from_bytes(data[byte : byte + 3].ljust(3, b"\0"), "big")
        code = (chunk >> (24 - (bit_pos & 7) - n_bits)) & ((1 << n_bits) - 1)
        bit_pos += n_bits
        if code == _LZW_CLEAR:
            del table[258:]
            n_bits = 9
            prev = None
            continue
        if code == _LZW_EOI:
            break
        if prev is None:
            if code >= 256:
                raise UpstreamParseError("Corrupt LZW data in MS-NFI tile.")
            entry = table[code]
        elif code < len(table):
            entry = table[code]
            if len(table) < 4096:
                table.append(prev + entry[:1])
        elif code == len(table):
            entry = prev + prev[:1]
            table.append(entry)
        else:
            raise UpstreamParseError("Corrupt LZW data in MS-NFI tile.")
        out += entry
        prev = entry
        size = len(table)
        if size >= 2047:
            n_bits = 12
        elif size >= 1023:
            n_bits = 11
        elif size >= 511:
            n_bits = 10
    if len(out) < need:
        raise UpstreamParseError("MS-NFI tile ended before the requested pixel.")
    return bytes(out)


def _tile_values(tile: bytes, header: TiledGeoTiff, pixels: list[tuple[int, int]]) -> list[int]:
    """Values of tile-relative (row, col) pixels, decoding only as far as needed."""
    offsets = [(r * header.tile_width + c) * 2 for r, c in pixels]
    decoded = lzw_decode(tile, max(offsets) + 2)
    return [struct.unpack_from("<H", decoded, o)[0] for o in offsets]


class LukeMvmiClient(BaseSpatialClient):
    """Read MS-NFI 2023 pixel windows from the nationwide GeoTIFFs (no key)."""

    def __init__(self, *, settings: Settings, http_client: httpx.AsyncClient) -> None:
        super().__init__(http_client=http_client, base_url=settings.luke_mvmi_base_url)
        self._headers: dict[str, TiledGeoTiff] = {}

    def _path(self, theme: str) -> str:
        return f"/{theme}_vmi1x_1923.tif"

    async def _range(self, theme: str, start: int, length: int, operation: str) -> bytes:
        body, status = await self._request_bytes(
            "GET",
            f"{self._base_url}{self._path(theme)}",
            headers={"Range": f"bytes={start}-{start + length - 1}", "Accept": "image/tiff"},
            operation=operation,
        )
        if status != 206:
            raise UpstreamParseError(
                f"MS-NFI server ignored the Range request during {operation}.",
                details={"upstream_status": status, "operation": operation},
            )
        return body

    async def _header(self, theme: str) -> TiledGeoTiff:
        header = self._headers.get(theme)
        if header is None:
            data = await self._range(theme, 0, HEADER_BYTES, "luke_mvmi_header")
            header = parse_geotiff_header(data)
            self._headers[theme] = header
        return header

    async def sample_window(
        self, theme: str, easting: float, northing: float, size: int
    ) -> list[int]:
        """Raw uint16 values of the size x size window centred on an EPSG:3067 point.

        Pixels outside the raster are reported as NODATA_OUTSIDE.
        """
        header = await self._header(theme)
        row0 = math.floor((header.origin_y - northing) / header.pixel_size) - size // 2
        col0 = math.floor((easting - header.origin_x) / header.pixel_size) - size // 2
        by_tile: dict[int, list[tuple[int, int]]] = {}
        outside = 0
        for row in range(row0, row0 + size):
            for col in range(col0, col0 + size):
                if not (0 <= row < header.height and 0 <= col < header.width):
                    outside += 1
                    continue
                tile = (row // header.tile_height) * header.tiles_across + col // header.tile_width
                by_tile.setdefault(tile, []).append(
                    (row % header.tile_height, col % header.tile_width)
                )

        async def read_tile(tile: int, pixels: list[tuple[int, int]]) -> list[int]:
            offset, length = header.tile_offsets[tile], header.tile_byte_counts[tile]
            if offset == 0 or length == 0:  # sparse tile: no data written
                return [NODATA_OUTSIDE] * len(pixels)
            if length > MAX_TILE_BYTES:
                raise UpstreamParseError("MS-NFI tile is larger than expected.")
            data = await self._range(theme, offset, length, "luke_mvmi_tile")
            return await asyncio.to_thread(_tile_values, data, header, pixels)

        results = await asyncio.gather(*(read_tile(t, p) for t, p in by_tile.items()))
        return [v for values in results for v in values] + [NODATA_OUTSIDE] * outside
