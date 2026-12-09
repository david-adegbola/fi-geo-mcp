"""Build a private, self-contained usage dashboard from the daily snapshots.

    python scripts/stats/dashboard.py <stats-dir>

Reads <stats-dir>/snapshots/*.json (written by snapshot.py) and writes
<stats-dir>/dashboard.html: one file, no external requests, open it in a browser.

Merging rules:
- Daily series (PyPI breakdowns, GitHub views and clones): for each date the newest
  snapshot that covers it wins, and a snapshot's own date and later are dropped
  because that day was still being counted when it was taken.
- Point-in-time totals (stars, Docker pulls, Zenodo, .mcpb downloads): one value per snapshot.
- Referrers and popular pages: the newest snapshot only (GitHub reports them for 14 days).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

# Installers that mean a person or a project resolving the package. Everything else
# (blank user agent, bandersnatch, Nexus, Artifactory, Bazel, ...) is a mirror, a cache
# or unknown, shown separately so it never inflates the headline.
PACKAGE_INSTALLERS = {"pip", "uv", "poetry", "pdm", "pipenv", "hatch", "pipx"}
BREAKDOWNS = ("by_country", "by_installer", "by_version", "by_system")
# GoatCounter (docs site): visitors per day, then [date, name, visitors] rows.
DOCS_SERIES = ("visitors", "pages", "toprefs", "locations", "browsers", "systems", "sizes")
TEMPLATE = Path(__file__).with_name("dashboard_template.html")


def load_snapshots(stats_dir: Path) -> list[dict[str, Any]]:
    files = sorted((stats_dir / "snapshots").glob("*.json"))
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]


def _merge_daily(snapshots: list[dict[str, Any]], pick) -> dict[str, list[Any]]:
    """date -> rows for that date, newest covering snapshot wins; partial days dropped."""
    merged: dict[str, list[Any]] = {}
    for snap in sorted(snapshots, key=lambda s: s["date"]):
        rows = pick(snap)
        if rows is None:
            continue
        by_date: dict[str, list[Any]] = {}
        for row in rows:
            if row[0] < snap["date"]:
                by_date.setdefault(row[0], []).append(row)
        merged.update(by_date)
    return dict(sorted(merged.items()))


def _flatten(merged: dict[str, list[Any]]) -> list[Any]:
    return [row for rows in merged.values() for row in rows]


def build_payload(snapshots: list[dict[str, Any]]) -> dict[str, Any]:
    if not snapshots:
        raise ValueError("no snapshots found")
    snapshots = sorted(snapshots, key=lambda s: s["date"])
    latest = snapshots[-1]

    pypi = {
        name: _flatten(_merge_daily(snapshots, lambda s, n=name: (s.get("pypi") or {}).get(n)))
        for name in BREAKDOWNS
    }
    installs: dict[str, list[int]] = {}
    for date, installer, count in pypi["by_installer"]:
        day = installs.setdefault(date, [0, 0])
        day[0 if installer in PACKAGE_INSTALLERS else 1] += count

    views = _flatten(_merge_daily(snapshots, lambda s: (s.get("traffic") or {}).get("views")))
    clones = _flatten(_merge_daily(snapshots, lambda s: (s.get("traffic") or {}).get("clones")))

    history = []
    for snap in snapshots:
        github, ghcr, zenodo = snap.get("github"), snap.get("ghcr"), snap.get("zenodo")
        history.append(
            {
                "date": snap["date"],
                "stars": github["stars"] if github else None,
                "forks": github["forks"] if github else None,
                "mcpb": (
                    sum(
                        a["downloads"]
                        for a in github["release_assets"]
                        if a["name"].endswith(".mcpb")
                    )
                    if github
                    else None
                ),
                "docker": ghcr["total_downloads"] if ghcr else None,
                "zenodo_downloads": zenodo["downloads"] if zenodo else None,
                "zenodo_views": zenodo["views"] if zenodo else None,
            }
        )

    docs = {
        name: _flatten(
            _merge_daily(snapshots, lambda s, n=name: (s.get("goatcounter") or {}).get(n))
        )
        for name in DOCS_SERIES
    }
    docs["configured"] = any("goatcounter" in s.get("sources", []) for s in snapshots)

    latest_traffic = latest.get("traffic") or {}
    return {
        "docs": docs,
        "repository": latest.get("repository"),
        "collected_at": latest["collected_at"],
        "snapshot_count": len(snapshots),
        "errors": latest.get("errors", {}),
        "installs": [[d, *v] for d, v in sorted(installs.items())],
        "country": pypi["by_country"],
        "version": pypi["by_version"],
        "system": pypi["by_system"],
        "views": views,
        "clones": clones,
        "referrers": latest_traffic.get("referrers", []),
        "paths": latest_traffic.get("paths", []),
        "history": history,
    }


def render(payload: dict[str, Any]) -> str:
    # Keep '</script>' and friends inert inside the inline JSON block.
    data = json.dumps(payload, separators=(",", ":")).replace("<", "\\u003c")
    return TEMPLATE.read_text(encoding="utf-8").replace("/*__DATA__*/null", data)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: dashboard.py <stats-dir>", file=sys.stderr)
        return 2
    stats_dir = Path(args[0])
    try:
        payload = build_payload(load_snapshots(stats_dir))
    except ValueError as exc:
        print(f"error: {exc} in {stats_dir / 'snapshots'}", file=sys.stderr)
        return 1
    target = stats_dir / "dashboard.html"
    target.write_text(render(payload), encoding="utf-8")
    print(f"wrote {target} from {payload['snapshot_count']} snapshot(s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
