"""Build a private, self-contained "people" dashboard from the daily snapshots.

    python scripts/stats/dashboard.py <stats-dir>

Reads <stats-dir>/snapshots/*.json (written by snapshot.py) and writes
<stats-dir>/dashboard.html: one file, no external requests, open it in a browser.

The page shows only signals that come from people: likely installers (see PERSON_MAX_VERSIONS),
docs-site visitors (GoatCounter), GitHub's unique visitors and stars. Raw downloads, mirrors,
clones, Docker pulls and the like stay in the snapshots but are not shown, because they cannot
be told apart from machines.

Merging rules:
- Daily series: for each date the newest snapshot that covers it wins, and a snapshot's own
  date and later are dropped because that day was still being counted when it was taken.
- Stars: one value per snapshot. Referrers and GitHub's 14-day uniques: the newest snapshot.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

# A likely client (same day, country, OS, installer and Python; real installers only, CI
# excluded; see snapshot.PYPI_CLIENTS_QUERY) counts as one person when it fetched at most this
# many versions that day. Scanners and dependency crawlers fetch every release; people install
# the current one, occasionally the one before.
PERSON_MAX_VERSIONS = 2
# GoatCounter (docs site): visitors per day, then [date, name, visitors] rows.
DOCS_SERIES = ("visitors", "pages", "toprefs", "locations")
TEMPLATE = Path(__file__).with_name("dashboard_template.html")


def load_snapshots(stats_dir: Path) -> list[dict[str, Any]]:
    files = sorted((stats_dir / "snapshots").glob("*.json"))
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]


def _merge_daily(snapshots: list[dict[str, Any]], pick) -> list[Any]:
    """Rows from every snapshot, newest covering snapshot winning per date; partial days dropped."""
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
    return [row for _, rows in sorted(merged.items()) for row in rows]


def people_rows(clients: list[list[Any]]) -> list[list[Any]]:
    """[date, country, people] from client rows [date, country, os, installer, py, versions, n]."""
    people: dict[tuple[str, str], int] = {}
    for date, country, _os, _installer, _python, versions, _downloads in clients:
        if versions <= PERSON_MAX_VERSIONS:
            people[(date, country)] = people.get((date, country), 0) + 1
    return [[date, country, n] for (date, country), n in sorted(people.items())]


def build_payload(snapshots: list[dict[str, Any]]) -> dict[str, Any]:
    if not snapshots:
        raise ValueError("no snapshots found")
    snapshots = sorted(snapshots, key=lambda s: s["date"])
    latest = snapshots[-1]
    clients = _merge_daily(snapshots, lambda s: (s.get("pypi") or {}).get("clients"))

    docs: dict[str, Any] = {
        name: _merge_daily(snapshots, lambda s, n=name: (s.get("goatcounter") or {}).get(n))
        for name in DOCS_SERIES
    }
    docs["configured"] = any("goatcounter" in s.get("sources", []) for s in snapshots)

    traffic = latest.get("traffic") or {}
    return {
        "repository": latest.get("repository"),
        "collected_at": latest["collected_at"],
        "snapshot_count": len(snapshots),
        "errors": latest.get("errors", {}),
        # The days the PyPI data covers, so "0 people" on a day is distinguishable from no data.
        "people_days": sorted({row[0] for row in clients}),
        "people": people_rows(clients),
        "docs": docs,
        "github_uniques_14d": traffic.get("uniques_14d"),
        "github_referrers": traffic.get("referrers", []),
        "stars": [[s["date"], s["github"]["stars"]] for s in snapshots if s.get("github")],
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
