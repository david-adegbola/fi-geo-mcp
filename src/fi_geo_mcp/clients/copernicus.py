"""Copernicus Data Space Ecosystem client: Sentinel-2 NDVI via the Statistical API.

Credentials are the caller's own OAuth client (never a shared server credential over HTTP).
A token is fetched per call and never cached, logged or returned.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

import httpx

from fi_geo_mcp.clients.base import BaseSpatialClient
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import UpstreamAuthError, UpstreamParseError
from fi_geo_mcp.schemas.vegetation import NdviInterval

COPERNICUS_AUTH_HINT = (
    "Verify the Copernicus Data Space OAuth client sent in X-Copernicus-Client-Id and "
    "X-Copernicus-Client-Secret (create one in the CDSE dashboard)."
)
NDVI_EVALSCRIPT = """//VERSION=3
function setup() {
  return {
    input: [{ bands: ["B04", "B08", "SCL", "dataMask"] }],
    output: [
      { id: "ndvi", bands: 1, sampleType: "FLOAT32" },
      { id: "dataMask", bands: 1 }
    ]
  };
}
// SCL 3 cloud shadow, 8-10 cloud / cirrus, 11 snow: masked out.
const MASKED_SCL = [3, 8, 9, 10, 11];
function evaluatePixel(s) {
  const ndvi = (s.B08 - s.B04) / (s.B08 + s.B04);
  const clear = s.dataMask === 1 && !MASKED_SCL.includes(s.SCL) && isFinite(ndvi);
  return { ndvi: [ndvi], dataMask: [clear ? 1 : 0] };
}
"""


class CopernicusClient(BaseSpatialClient):
    def __init__(self, *, settings: Settings, http_client: httpx.AsyncClient) -> None:
        super().__init__(http_client=http_client, base_url=settings.copernicus_statistics_url)
        self._token_url = settings.copernicus_token_url
        self._statistics_url = settings.copernicus_statistics_url

    async def _access_token(self, client_id: str, client_secret: str) -> str:
        payload = await self._post_json(
            self._token_url,
            form={
                "grant_type": "client_credentials",
                "client_id": client_id,
                "client_secret": client_secret,
            },
            operation="copernicus_token",
            secret_value_override=client_secret,
            auth_hint=COPERNICUS_AUTH_HINT,
        )
        token = payload.get("access_token")
        if not isinstance(token, str) or not token:
            raise UpstreamAuthError(
                "Copernicus token endpoint returned no access token. " + COPERNICUS_AUTH_HINT
            )
        return token

    async def ndvi_statistics(
        self,
        *,
        geometry_tm35fin: dict[str, Any],
        start: dt.date,
        end: dt.date,
        interval_days: int,
        max_cloud_coverage: int,
        client_id: str,
        client_secret: str,
    ) -> tuple[list[NdviInterval], int]:
        token = await self._access_token(client_id, client_secret)
        request = {
            "input": {
                "bounds": {
                    "geometry": geometry_tm35fin,
                    "properties": {"crs": "http://www.opengis.net/def/crs/EPSG/0/3067"},
                },
                "data": [
                    {
                        "type": "sentinel-2-l2a",
                        "dataFilter": {"maxCloudCoverage": max_cloud_coverage},
                    }
                ],
            },
            "aggregation": {
                "timeRange": {
                    "from": f"{start.isoformat()}T00:00:00Z",
                    "to": f"{(end + dt.timedelta(days=1)).isoformat()}T00:00:00Z",
                },
                "aggregationInterval": {"of": f"P{interval_days}D"},
                "resx": 10,
                "resy": 10,
                "evalscript": NDVI_EVALSCRIPT,
            },
            "calculations": {"default": {}},
        }
        payload = await self._post_json(
            self._statistics_url,
            json_body=request,
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            operation="copernicus_statistics",
            secret_value_override=client_secret,
            auth_hint=COPERNICUS_AUTH_HINT,
        )
        return parse_statistics(payload)


def _num(value: Any, ndigits: int = 4) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return round(float(value), ndigits)
    return None  # e.g. "NaN" strings for empty intervals


def parse_statistics(payload: dict[str, Any]) -> tuple[list[NdviInterval], int]:
    data = payload.get("data")
    if not isinstance(data, list):
        raise UpstreamParseError("Copernicus Statistical API response has no 'data' list.")
    intervals: list[NdviInterval] = []
    skipped = 0
    for item in data:
        if not isinstance(item, dict):
            continue
        interval = item.get("interval") or {}
        try:
            stats = item["outputs"]["ndvi"]["bands"]["B0"]["stats"]
        except (KeyError, TypeError):
            skipped += 1
            continue
        samples = stats.get("sampleCount") or 0
        no_data = stats.get("noDataCount") or 0
        valid = samples - no_data
        if not isinstance(samples, int) or samples <= 0 or valid <= 0:
            skipped += 1
            continue
        intervals.append(
            NdviInterval(
                start=str(interval.get("from", ""))[:10],
                end=str(interval.get("to", ""))[:10],
                mean=_num(stats.get("mean")),
                min=_num(stats.get("min")),
                max=_num(stats.get("max")),
                std_dev=_num(stats.get("stDev")),
                valid_fraction=round(valid / samples, 3),
            )
        )
    return intervals, skipped
