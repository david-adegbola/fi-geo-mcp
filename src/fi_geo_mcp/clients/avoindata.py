"""avoindata.suomi.fi CKAN catalogue client (dataset metadata search, no API key)."""

from __future__ import annotations

import json
from typing import Any

import httpx

from fi_geo_mcp.clients.base import BaseSpatialClient
from fi_geo_mcp.config import Settings
from fi_geo_mcp.errors import UpstreamParseError
from fi_geo_mcp.schemas.datasets import DatasetSummary

AVOINDATA_PACKAGE_SEARCH_PATH = "/data/api/3/action/package_search"
MAX_DESCRIPTION_CHARS = 300
MAX_RESOURCE_URLS = 5


class AvoindataClient(BaseSpatialClient):
    """Async client for the avoindata.suomi.fi CKAN `package_search` action."""

    def __init__(self, *, settings: Settings, http_client: httpx.AsyncClient) -> None:
        super().__init__(http_client=http_client, base_url=settings.avoindata_base_url)

    async def search_datasets(
        self, *, query: str, limit: int, lang: str
    ) -> tuple[int, list[DatasetSummary]]:
        payload = await self._get_json(
            AVOINDATA_PACKAGE_SEARCH_PATH,
            params={"q": query, "rows": limit},
            operation="avoindata_dataset_search",
        )
        result = payload.get("result")
        if payload.get("success") is not True or not isinstance(result, dict):
            raise UpstreamParseError("avoindata.suomi.fi returned an unsuccessful search response.")
        raw = result.get("results")
        if not isinstance(raw, list):
            raise UpstreamParseError("avoindata.suomi.fi response is missing a 'results' list.")
        count = result.get("count")
        total = count if isinstance(count, int) else len(raw)
        datasets = [
            _parse_dataset(item, lang=lang, base_url=self._base_url)
            for item in raw[:limit]
            if isinstance(item, dict)
        ]
        return total, datasets


def _translated(value: Any, lang: str) -> str | None:
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            return value.strip() or None
    if isinstance(value, dict):
        for key in (lang, "fi", "en", "sv"):
            text = value.get(key)
            if isinstance(text, str) and text.strip():
                return text.strip()
    return None


def _parse_dataset(item: dict[str, Any], *, lang: str, base_url: str) -> DatasetSummary:
    name = str(item.get("name") or item.get("id") or "unknown")
    org_raw = item.get("organization")
    org: dict[str, Any] = org_raw if isinstance(org_raw, dict) else {}
    resources = [r for r in item.get("resources") or [] if isinstance(r, dict)]
    formats = sorted({f for r in resources if (f := str(r.get("format") or "").strip())})
    urls = [str(r["url"]) for r in resources if str(r.get("url") or "").startswith("https://")]
    description = _translated(item.get("notes_translated"), lang) or item.get("notes")
    if isinstance(description, str):
        description = " ".join(description.split())
        if len(description) > MAX_DESCRIPTION_CHARS:
            description = description[: MAX_DESCRIPTION_CHARS - 1].rstrip() + "…"
    modified = item.get("metadata_modified")
    return DatasetSummary(
        dataset_id=name,
        title=_translated(item.get("title_translated"), lang) or str(item.get("title") or name),
        publisher=_translated(org.get("title_translated"), lang) or org.get("title"),
        license=item.get("license_title") or item.get("license_id"),
        formats=formats,
        modified=modified[:10] if isinstance(modified, str) else None,
        description=description or None,
        landing_url=f"{base_url}/data/{lang}/dataset/{name}",
        resource_urls=urls[:MAX_RESOURCE_URLS],
    )
