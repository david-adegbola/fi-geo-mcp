"""Collect one day's usage snapshot for fi-geo-mcp from public download and traffic sources.

Nothing here touches the MCP server or its users: every number comes from a service that
already counts downloads or page views (PyPI via ClickHouse's public dataset, GitHub, GHCR,
Zenodo, and GoatCounter for the docs site when configured). Each source is collected on its
own; a failing source is recorded as an error and the others are still written.

Usage (stdlib only, Python 3.12):

    python scripts/stats/snapshot.py --out <stats-dir> [--pypi-days 35]

Environment:
    STATS_REPOSITORY  owner/repo whose stats are collected (default david-adegbola/fi-geo-mcp)
    STATS_TOKEN       GitHub token with Administration: read on that repo (needed for traffic)
    PYPI_PROJECT      PyPI project name (default fi-geo-mcp)
    GHCR_PACKAGE      container package name (default fi-geo-mcp)
    ZENODO_CONCEPT_ID Zenodo concept record id (default 24969296)
    GOATCOUNTER_CODE  docs-site GoatCounter code (optional, with GOATCOUNTER_TOKEN)
    GOATCOUNTER_TOKEN GoatCounter API key with "read statistics" (optional)
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
USER_AGENT = "fi-geo-mcp-stats/1 (+https://github.com/david-adegbola/fi-geo-mcp)"
CLICKHOUSE_URL = "https://sql-clickhouse.clickhouse.com/?user=demo"
TIMEOUT_S = 30

# ClickHouse public PyPI dataset: one query per breakdown, all filtered by project and date.
PYPI_QUERIES = {
    "by_country": (
        "SELECT toString(date), country_code, sum(count) "
        "FROM pypi.pypi_downloads_per_day_by_version_by_country "
        "WHERE project = {project:String} AND date >= today() - {days:UInt32} "
        "GROUP BY 1, 2 ORDER BY 1, 2"
    ),
    "by_installer": (
        "SELECT toString(date), installer, sum(count) "
        "FROM pypi.pypi_downloads_per_day_by_version_by_installer_by_type "
        "WHERE project = {project:String} AND date >= today() - {days:UInt32} "
        "GROUP BY 1, 2 ORDER BY 1, 2"
    ),
    "by_version": (
        "SELECT toString(date), version, sum(count) "
        "FROM pypi.pypi_downloads_per_day_by_version "
        "WHERE project = {project:String} AND date >= today() - {days:UInt32} "
        "GROUP BY 1, 2 ORDER BY 1, 2"
    ),
    "by_system": (
        "SELECT toString(date), system, sum(count) "
        "FROM pypi.pypi_downloads_per_day_by_version_by_system "
        "WHERE project = {project:String} AND date >= today() - {days:UInt32} "
        "GROUP BY 1, 2 ORDER BY 1, 2"
    ),
}

# Downloads grouped into likely clients (same day, country, OS, installer and Python), from
# the raw table, which has the CI flag: real installers only, CI excluded. The dashboard
# counts a client as a person when it fetched at most two versions that day; crawlers and
# scanners fetch every version.
PYPI_CLIENTS_QUERY = (
    "SELECT toString(date), country_code, system, installer, python_minor, "
    "uniqExact(version), count() "
    "FROM pypi.pypi "
    "WHERE project = {project:String} AND date >= today() - {days:UInt32} "
    "AND installer IN ('pip', 'uv', 'poetry', 'pdm', 'pipenv', 'hatch', 'pipx') "
    "AND ci != 'true' "
    "GROUP BY 1, 2, 3, 4, 5 ORDER BY 1"
)

Fetch = Callable[..., bytes]


def http_get(
    url: str, *, headers: dict[str, str] | None = None, data: bytes | None = None
) -> bytes:
    """GET (or POST when data is given) an https URL and return the body."""
    if not url.startswith("https://"):
        raise ValueError(f"refusing non-https URL: {url}")
    request = urllib.request.Request(  # noqa: S310 - scheme checked above
        url, data=data, headers={"User-Agent": USER_AGENT, **(headers or {})}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT_S) as response:  # noqa: S310
        return response.read()


def _rows(raw: bytes) -> list[list[Any]]:
    """Rows of a ClickHouse JSONCompact response, with the count column as int."""
    rows = json.loads(raw)["data"]
    return [[date, key, int(count)] for date, key, count in rows]


def collect_pypi(fetch: Fetch, project: str, days: int) -> dict[str, Any]:
    params = urllib.parse.urlencode({"param_project": project, "param_days": str(days)})
    out: dict[str, Any] = {"project": project, "days": days}
    for name, query in PYPI_QUERIES.items():
        raw = fetch(f"{CLICKHOUSE_URL}&{params}", data=f"{query} FORMAT JSONCompact".encode())
        out[name] = _rows(raw)
    raw = fetch(
        f"{CLICKHOUSE_URL}&{params}", data=f"{PYPI_CLIENTS_QUERY} FORMAT JSONCompact".encode()
    )
    out["clients"] = [
        [date, country, system, installer, python, int(versions), int(downloads)]
        for date, country, system, installer, python, versions, downloads in json.loads(raw)["data"]
    ]
    return out


def _github(fetch: Fetch, path: str, token: str | None) -> Any:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return json.loads(fetch(f"https://api.github.com{path}", headers=headers))


def collect_github(fetch: Fetch, repo: str, token: str | None) -> dict[str, Any]:
    meta = _github(fetch, f"/repos/{repo}", token)
    releases = _github(fetch, f"/repos/{repo}/releases?per_page=100", token)
    return {
        "stars": meta["stargazers_count"],
        "forks": meta["forks_count"],
        "watchers": meta["subscribers_count"],
        "open_issues": meta["open_issues_count"],
        "release_assets": [
            {
                "release": rel["tag_name"],
                "name": asset["name"],
                "downloads": asset["download_count"],
            }
            for rel in releases
            for asset in rel.get("assets", [])
        ],
    }


def collect_traffic(fetch: Fetch, repo: str, token: str | None) -> dict[str, Any]:
    if not token:
        raise RuntimeError("STATS_TOKEN not set; GitHub traffic needs Administration: read")
    views = _github(fetch, f"/repos/{repo}/traffic/views?per=day", token)
    clones = _github(fetch, f"/repos/{repo}/traffic/clones?per=day", token)
    return {
        # GitHub's own unique-visitor count for its 14-day window (summing daily uniques
        # would count a returning visitor once per day).
        "uniques_14d": views["uniques"],
        "views": [[v["timestamp"][:10], v["count"], v["uniques"]] for v in views["views"]],
        "clones": [[c["timestamp"][:10], c["count"], c["uniques"]] for c in clones["clones"]],
        "referrers": _github(fetch, f"/repos/{repo}/traffic/popular/referrers", token),
        "paths": [
            {"path": p["path"], "count": p["count"], "uniques": p["uniques"]}
            for p in _github(fetch, f"/repos/{repo}/traffic/popular/paths", token)
        ],
    }


_SUFFIX = {"": 1, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}


def parse_ghcr_downloads(html: str) -> int:
    """The 'Total downloads' figure on a GHCR package page ('57', '1.2K', '232M')."""
    text = re.sub(r"<[^>]+>", " ", html)
    match = re.search(r"Total downloads\s+([\d.,]+)\s*([KMB]?)\b", text)
    if not match:
        raise ValueError("'Total downloads' not found on the package page")
    number, suffix = match.groups()
    return round(float(number.replace(",", "")) * _SUFFIX[suffix])


def collect_ghcr(fetch: Fetch, repo: str, package: str) -> dict[str, Any]:
    page = fetch(f"https://github.com/{repo}/pkgs/container/{package}").decode("utf-8", "replace")
    return {"package": package, "total_downloads": parse_ghcr_downloads(page)}


def collect_zenodo(fetch: Fetch, concept_id: str) -> dict[str, Any]:
    record = json.loads(fetch(f"https://zenodo.org/api/records/{concept_id}"))
    stats = record["stats"]
    return {
        "latest_record": record["id"],
        "downloads": stats["downloads"],
        "unique_downloads": stats["unique_downloads"],
        "views": stats["views"],
        "unique_views": stats["unique_views"],
    }


GOATCOUNTER_CODE_RE = re.compile(r"^[a-z0-9-]{2,50}$")
# /stats/{page} only reports totals for a range, so these are fetched one day at a time.
GOATCOUNTER_BREAKDOWNS = ("toprefs", "locations", "browsers", "systems", "sizes")
GOATCOUNTER_BREAKDOWN_DAYS = 14  # GoatCounter has data only from sign-up; no long backfill
GOATCOUNTER_MAX_WINDOW_DAYS = 400


def _goatcounter(
    fetch: Fetch, code: str, token: str, path: str, params: dict[str, Any], sleep
) -> Any:
    url = f"https://{code}.goatcounter.com/api/v0/{path}?{urllib.parse.urlencode(params)}"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    for attempt in range(3):
        try:
            body = fetch(url, headers=headers)
        except urllib.error.HTTPError as exc:
            # 4 requests/second; on 429 wait for the reset GoatCounter reports, then retry.
            if exc.code == 429 and attempt < 2:
                reset = exc.headers.get("X-Rate-Limit-Reset") if exc.headers else None
                sleep(min(float(reset or 1), 10))
                continue
            # Name the endpoint and keep GoatCounter's explanation; neither contains the key.
            try:
                detail = exc.read().decode("utf-8", "replace").strip()[:200]
            except (OSError, AttributeError):
                detail = ""
            raise RuntimeError(f"{path}: HTTP {exc.code} {detail or exc.reason}") from None
        sleep(0.3)
        return json.loads(body)
    raise RuntimeError("unreachable")


def collect_goatcounter(
    fetch: Fetch, code: str, token: str, days: int, now: datetime, sleep=time.sleep
) -> dict[str, Any]:
    if not GOATCOUNTER_CODE_RE.match(code):
        raise ValueError("GOATCOUNTER_CODE must be the site code (letters, digits, hyphens)")
    # Plain dates: GoatCounter treats them as whole, inclusive days in the account's timezone.
    # With hour timestamps, /stats/{page} widens the range to every day it touches, so a
    # 00:00-23:00 UTC "day" also pulled in the next Helsinki day. Today stays partial here;
    # the dashboard drops each snapshot's own date.
    today = now.date()
    window = {
        "start": (today - timedelta(days=min(days, GOATCOUNTER_MAX_WINDOW_DAYS))).isoformat(),
        "end": today.isoformat(),
    }

    def get(path: str, params: dict[str, Any]) -> Any:
        return _goatcounter(fetch, code, token, path, params, sleep)

    total = get("stats/total", window)
    hits = get("stats/hits", {**window, "limit": 100})
    out: dict[str, Any] = {
        "visitors": [[s["day"][:10], s["daily"]] for s in total.get("stats") or []],
        "pages": [
            [s["day"][:10], hit["path"], s["daily"]]
            for hit in hits.get("hits") or []
            if not hit.get("event")
            for s in hit.get("stats") or []
            if s["daily"]
        ],
    }
    for page in GOATCOUNTER_BREAKDOWNS:
        out[page] = []
    for back in range(min(days, GOATCOUNTER_BREAKDOWN_DAYS), 0, -1):
        day = (today - timedelta(days=back)).isoformat()
        for page in GOATCOUNTER_BREAKDOWNS:
            stats = get(f"stats/{page}", {"start": day, "end": day, "limit": 20}).get("stats")
            # Sizes come with an empty name ("phone", "desktop" are in id) and zero rows.
            out[page] += [
                [day, s.get("name") or s.get("id") or "", s["count"]]
                for s in stats or []
                if s.get("count")
            ]
    return out


def collect(
    fetch: Fetch, env: dict[str, str], pypi_days: int, now: datetime, sleep=time.sleep
) -> dict[str, Any]:
    repo = env.get("STATS_REPOSITORY") or "david-adegbola/fi-geo-mcp"
    token = env.get("STATS_TOKEN") or None
    sources: dict[str, Callable[[], dict[str, Any]]] = {
        "pypi": lambda: collect_pypi(fetch, env.get("PYPI_PROJECT") or "fi-geo-mcp", pypi_days),
        "github": lambda: collect_github(fetch, repo, token),
        "traffic": lambda: collect_traffic(fetch, repo, token),
        "ghcr": lambda: collect_ghcr(fetch, repo, env.get("GHCR_PACKAGE") or "fi-geo-mcp"),
        "zenodo": lambda: collect_zenodo(fetch, env.get("ZENODO_CONCEPT_ID") or "24969296"),
    }
    gc_code, gc_token = env.get("GOATCOUNTER_CODE"), env.get("GOATCOUNTER_TOKEN")
    if gc_code and gc_token:  # optional: skipped quietly until the docs counter is set up
        sources["goatcounter"] = lambda: collect_goatcounter(
            fetch, gc_code, gc_token, pypi_days, now, sleep
        )
    snapshot: dict[str, Any] = {
        "schema": SCHEMA_VERSION,
        "date": now.date().isoformat(),
        "collected_at": now.isoformat(timespec="seconds"),
        "repository": repo,
        "sources": list(sources),
        "errors": {},
    }
    for name, run in sources.items():
        try:
            snapshot[name] = run()
        except (urllib.error.URLError, OSError, KeyError, ValueError, RuntimeError) as exc:
            # Never echo headers or tokens: the message is the exception text only.
            snapshot["errors"][name] = f"{type(exc).__name__}: {exc}"
    return snapshot


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", required=True, type=Path, help="stats directory")
    parser.add_argument(
        "--pypi-days",
        type=int,
        default=35,
        help="days of PyPI history to fetch (use a large value once to backfill)",
    )
    args = parser.parse_args(argv)

    snapshot = collect(http_get, dict(os.environ), args.pypi_days, datetime.now(UTC))
    target = args.out / "snapshots" / f"{snapshot['date']}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(snapshot, indent=1, sort_keys=True) + "\n", encoding="utf-8")

    for name, error in snapshot["errors"].items():
        print(f"warning: {name}: {error}", file=sys.stderr)
    print(f"wrote {target}", file=sys.stderr)
    # Fail only when nothing at all could be collected.
    return 1 if len(snapshot["errors"]) == len(snapshot["sources"]) else 0


if __name__ == "__main__":
    sys.exit(main())
