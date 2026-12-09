"""Offline tests for the private usage-stats scripts (scripts/stats/)."""

from __future__ import annotations

import importlib.util
import io
import json
import re
import sys
import urllib.error
import urllib.parse
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType

import pytest

STATS_DIR = Path(__file__).resolve().parents[1] / "scripts" / "stats"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"stats_{name}", STATS_DIR / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


snapshot = _load("snapshot")
dashboard = _load("dashboard")

NOW = datetime(2026, 12, 9, 5, 17, tzinfo=UTC)


def _ch(rows: list[list[object]]) -> bytes:
    return json.dumps({"data": [[d, k, str(n)] for d, k, n in rows]}).encode()


def fake_fetch(url: str, *, headers: dict[str, str] | None = None, data: bytes | None = None):
    if url.startswith(snapshot.CLICKHOUSE_URL):
        query = (data or b"").decode()
        assert "{project:String}" in query  # the project name travels as a parameter
        assert "param_project=fi-geo-mcp" in url
        if "uniqExact(version)" in query:  # likely clients: real installers, no CI
            assert "ci != 'true'" in query and "FROM pypi.pypi " in query
            rows = [
                ["2026-12-08", "SE", "Linux", "pip", "3.12", "2", "2"],
                ["2026-12-08", "US", "Linux", "pip", "3.12", "7", "41"],
            ]
            return json.dumps({"data": rows}).encode()
        if "by_country" in query:
            return _ch([["2026-12-07", "FI", 5], ["2026-12-08", "DE", 2], ["2026-12-09", "FI", 1]])
        if "installer" in query:
            return _ch([["2026-12-07", "uv", 4], ["2026-12-07", "", 1], ["2026-12-08", "pip", 2]])
        return _ch([["2026-12-07", "1.5.1", 5]])
    if url.endswith("/traffic/views?per=day"):
        assert headers and headers["Authorization"] == "Bearer tok"
        return json.dumps(
            {
                "count": 9,
                "uniques": 3,
                "views": [{"timestamp": "2026-12-08T00:00:00Z", "count": 9, "uniques": 3}],
            }
        ).encode()
    if url.endswith("/traffic/clones?per=day"):
        return json.dumps({"clones": []}).encode()
    if url.endswith("/traffic/popular/referrers"):
        return b'[{"referrer": "github.com", "count": 4, "uniques": 2}]'
    if url.endswith("/traffic/popular/paths"):
        return b'[{"path": "/o/r", "title": "t", "count": 4, "uniques": 2}]'
    if url.endswith("/releases?per_page=100"):
        return json.dumps(
            [
                {
                    "tag_name": "v1.5.1",
                    "assets": [{"name": "fi-geo-mcp.mcpb", "download_count": 7}],
                }
            ]
        ).encode()
    if url.startswith("https://api.github.com/repos/"):
        return json.dumps(
            {
                "stargazers_count": 12,
                "forks_count": 1,
                "subscribers_count": 2,
                "open_issues_count": 0,
            }
        ).encode()
    if "/pkgs/container/" in url:
        return b"<span>Total downloads</span>\n <h3 title='1234'>1.2K</h3>"
    if url.startswith("https://zenodo.org/"):
        return json.dumps(
            {
                "id": 1,
                "stats": {"downloads": 3, "unique_downloads": 3, "views": 8, "unique_views": 5},
            }
        ).encode()
    raise AssertionError(f"unexpected URL {url}")


ENV = {"STATS_REPOSITORY": "o/r", "STATS_TOKEN": "tok"}


@pytest.mark.parametrize(
    ("html", "expected"),
    [
        ("<div>Total downloads</div><h3>57</h3>", 57),
        ("Total downloads <b>1.2K</b>", 1200),
        ("Total downloads\n\n 232M", 232_000_000),
        ("Total downloads 1,024", 1024),
    ],
)
def test_parse_ghcr_downloads(html: str, expected: int) -> None:
    assert snapshot.parse_ghcr_downloads(html) == expected


def test_parse_ghcr_downloads_missing() -> None:
    with pytest.raises(ValueError):
        snapshot.parse_ghcr_downloads("<html>nothing</html>")


def test_collect_all_sources() -> None:
    snap = snapshot.collect(fake_fetch, ENV, 35, NOW)
    assert snap["errors"] == {}
    assert snap["date"] == "2026-12-09"
    assert snap["pypi"]["by_installer"][0] == ["2026-12-07", "uv", 4]
    assert snap["github"]["release_assets"] == [
        {"release": "v1.5.1", "name": "fi-geo-mcp.mcpb", "downloads": 7}
    ]
    assert snap["traffic"]["views"] == [["2026-12-08", 9, 3]]
    assert snap["traffic"]["uniques_14d"] == 3
    assert snap["pypi"]["clients"][0] == ["2026-12-08", "SE", "Linux", "pip", "3.12", 2, 2]
    assert snap["ghcr"]["total_downloads"] == 1200
    assert snap["zenodo"]["downloads"] == 3


def test_collect_keeps_going_when_a_source_fails() -> None:
    def flaky(url: str, **kwargs):
        if url.startswith("https://zenodo.org/"):
            raise urllib.error.URLError("down")
        return fake_fetch(url, **kwargs)

    snap = snapshot.collect(flaky, {"STATS_REPOSITORY": "o/r"}, 35, NOW)
    assert set(snap["errors"]) == {"zenodo", "traffic"}  # traffic: no token
    assert "tok" not in json.dumps(snap)
    assert snap["pypi"] and snap["github"] and snap["ghcr"]


def test_http_get_refuses_plain_http() -> None:
    with pytest.raises(ValueError):
        snapshot.http_get("http://example.com")


def _client(date: str, country: str, versions: int, installer: str = "uv") -> list[object]:
    return [date, country, "Linux", installer, "3.12", versions, versions]


def _snap(date: str, clients: list[list[object]], stars: int) -> dict[str, object]:
    return {
        "schema": 1,
        "date": date,
        "collected_at": f"{date}T05:17:00+00:00",
        "repository": "o/r",
        "errors": {},
        "pypi": {"clients": clients},
        "github": {"stars": stars, "forks": 0, "release_assets": []},
        "traffic": {"uniques_14d": 9, "views": [], "clones": [], "referrers": [], "paths": []},
    }


def test_people_are_clients_with_at_most_two_versions_a_day() -> None:
    clients = [
        _client("2026-12-08", "SE", 2),  # current + previous release: a person
        _client("2026-12-08", "HK", 1),
        ["2026-12-08", "HK", "Darwin", "pip", "3.11", 1, 1],  # different setup: another person
        _client("2026-12-08", "US", 7),  # every release: a crawler
        _client("2026-12-08", "FI", 3),  # release checks
    ]
    assert dashboard.people_rows(clients) == [["2026-12-08", "HK", 2], ["2026-12-08", "SE", 1]]


def test_build_payload_newest_snapshot_wins_and_partial_days_drop() -> None:
    older = _snap(
        "2026-12-08", [_client("2026-12-07", "FI", 1), _client("2026-12-08", "FI", 1)], 10
    )
    newer = _snap(
        "2026-12-09",
        [
            _client("2026-12-07", "SE", 1),
            _client("2026-12-07", "US", 7),
            _client("2026-12-08", "JP", 2),
        ],
        12,
    )
    payload = dashboard.build_payload([newer, older])
    # 2026-12-07 comes from the newer snapshot; 2026-12-08 was the older one's own (partial) day.
    assert payload["people"] == [["2026-12-07", "SE", 1], ["2026-12-08", "JP", 1]]
    assert payload["people_days"] == ["2026-12-07", "2026-12-08"]
    assert payload["stars"] == [["2026-12-08", 10], ["2026-12-09", 12]]
    assert payload["github_uniques_14d"] == 9


def test_build_payload_shows_no_machine_numbers() -> None:
    snap = _snap("2026-12-09", [_client("2026-12-08", "SE", 1)], 1)
    snap["pypi"]["by_installer"] = [["2026-12-08", "", 2400]]
    snap["ghcr"] = {"total_downloads": 164}
    payload = dashboard.build_payload([snap])
    assert set(payload) == {
        "repository",
        "collected_at",
        "snapshot_count",
        "errors",
        "people_days",
        "people",
        "docs",
        "github_uniques_14d",
        "github_referrers",
        "stars",
    }
    assert "2400" not in json.dumps(payload) and "164" not in json.dumps(payload)


def test_build_payload_tolerates_missing_sources() -> None:
    snap = _snap("2026-12-09", [], 1)
    del snap["traffic"], snap["github"], snap["pypi"]
    snap["errors"] = {"traffic": "RuntimeError: no token"}
    payload = dashboard.build_payload([snap])
    assert payload["people"] == [] and payload["github_referrers"] == []
    assert payload["github_uniques_14d"] is None and payload["stars"] == []
    assert payload["errors"] == {"traffic": "RuntimeError: no token"}


def test_render_inlines_data_safely() -> None:
    snap = _snap("2026-12-09", [], 1)
    snap["traffic"]["referrers"] = [{"referrer": "</script><script>x()", "count": 1, "uniques": 1}]
    html = dashboard.render(dashboard.build_payload([snap]))
    assert "/*__DATA__*/" not in html
    assert "</script><script>x()" not in html
    assert html.count("</script>") == 2


def test_main_end_to_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(snapshot, "http_get", fake_fetch)
    for key, value in ENV.items():
        monkeypatch.setenv(key, value)
    assert snapshot.main(["--out", str(tmp_path)]) == 0
    assert len(list((tmp_path / "snapshots").glob("*.json"))) == 1
    assert dashboard.main([str(tmp_path)]) == 0
    assert "<h1>fi-geo-mcp: stats</h1>" in (tmp_path / "dashboard.html").read_text(encoding="utf-8")


def test_dashboard_without_snapshots(tmp_path: Path) -> None:
    assert dashboard.main([str(tmp_path)]) == 1


GC_ENV = {**ENV, "GOATCOUNTER_CODE": "fi-geo-docs", "GOATCOUNTER_TOKEN": "gc-secret"}


def gc_fetch(url: str, *, headers: dict[str, str] | None = None, data: bytes | None = None):
    if not url.startswith("https://fi-geo-docs.goatcounter.com/api/v0/"):
        return fake_fetch(url, headers=headers, data=data)
    assert headers and headers["Authorization"] == "Bearer gc-secret"
    query = dict(urllib.parse.parse_qsl(url.partition("?")[2]))
    # Plain dates only: with hour timestamps GoatCounter widens /stats/{page} to whole
    # account-timezone days, pulling in the next day (seen against the live API).
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", query["start"]), query
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", query["end"]), query
    if "/stats/sizes?" in url:
        assert query["start"] == query["end"]  # one whole day per breakdown request
        return json.dumps(
            {
                "stats": [
                    {"id": "phone", "name": "", "count": 0},
                    {"id": "desktop", "name": "", "count": 2},
                ]
            }
        ).encode()
    if "/stats/total?" in url:
        return json.dumps(
            {
                "total": 9,
                "stats": [{"day": "2026-12-07", "daily": 4}, {"day": "2026-12-08", "daily": 5}],
            }
        ).encode()
    if "/stats/hits?" in url:
        return json.dumps(
            {
                "hits": [
                    {
                        "path": "/start.html",
                        "event": False,
                        "stats": [
                            {"day": "2026-12-08", "daily": 3},
                            {"day": "2026-12-07", "daily": 0},
                        ],
                    },
                    {
                        "path": "copy-config",
                        "event": True,
                        "stats": [{"day": "2026-12-08", "daily": 7}],
                    },
                ]
            }
        ).encode()
    if "/stats/locations?" in url:
        return b'{"stats": [{"id": "FI", "name": "Finland", "count": 2}], "more": false}'
    return b'{"stats": [], "more": false}'


def test_goatcounter_collected_per_day_without_leaking_the_key() -> None:
    sleeps: list[float] = []
    snap = snapshot.collect(gc_fetch, GC_ENV, 35, NOW, sleep=sleeps.append)
    assert snap["errors"] == {}
    gc = snap["goatcounter"]
    assert gc["visitors"] == [["2026-12-07", 4], ["2026-12-08", 5]]
    assert gc["pages"] == [["2026-12-08", "/start.html", 3]]  # events and zero days dropped
    # One request per day for each breakdown, for the 14 days before the snapshot date.
    assert [r[0] for r in gc["locations"]][0] == "2026-11-25"
    assert [r[0] for r in gc["locations"]][-1] == "2026-12-08"
    assert len(gc["locations"]) == 14 and gc["locations"][-1][1:] == ["Finland", 2]
    assert len(sleeps) == 2 + 14 * 5  # paced under the 4 requests/second limit
    assert "gc-secret" not in json.dumps(snap)


def test_goatcounter_is_optional() -> None:
    snap = snapshot.collect(fake_fetch, ENV, 35, NOW, sleep=lambda _: None)
    assert "goatcounter" not in snap and "goatcounter" not in snap["errors"]
    assert "goatcounter" not in snap["sources"]


def test_goatcounter_rejects_a_bad_code() -> None:
    env = {**GC_ENV, "GOATCOUNTER_CODE": "evil.example.com/x"}
    snap = snapshot.collect(fake_fetch, env, 35, NOW, sleep=lambda _: None)
    assert snap["errors"]["goatcounter"].startswith("ValueError")


def test_goatcounter_waits_and_retries_on_429() -> None:
    calls = {"n": 0}
    waits: list[float] = []

    def limited(url: str, **kwargs):
        if "/stats/total?" in url and calls["n"] == 0:
            calls["n"] += 1
            raise urllib.error.HTTPError(
                url, 429, "Too Many Requests", {"X-Rate-Limit-Reset": "2"}, None
            )
        return gc_fetch(url, **kwargs)

    gc = snapshot.collect_goatcounter(limited, "fi-geo-docs", "gc-secret", 3, NOW, waits.append)
    assert waits[0] == 2.0 and gc["visitors"]


def test_goatcounter_sizes_use_id_and_skip_zero_rows() -> None:
    gc = snapshot.collect_goatcounter(gc_fetch, "fi-geo-docs", "gc-secret", 1, NOW, lambda _: None)
    assert gc["sizes"] == [["2026-12-08", "desktop", 2]]


def test_goatcounter_error_names_the_endpoint_and_reason() -> None:
    def failing(url: str, **kwargs):
        if "/stats/toprefs?" in url:
            body = io.BytesIO(b'{"error":"not found"}')
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, body)
        return gc_fetch(url, **kwargs)

    snap = snapshot.collect(failing, GC_ENV, 35, NOW, sleep=lambda _: None)
    error = snap["errors"]["goatcounter"]
    assert error == 'RuntimeError: stats/toprefs: HTTP 404 {"error":"not found"}'
    assert "gc-secret" not in error


def test_dashboard_payload_includes_docs_visitors() -> None:
    snap = snapshot.collect(gc_fetch, GC_ENV, 35, NOW, sleep=lambda _: None)
    payload = dashboard.build_payload([snap])
    assert payload["docs"]["configured"] is True
    assert payload["docs"]["visitors"] == [["2026-12-07", 4], ["2026-12-08", 5]]
    assert ["2026-12-08", "Finland", 2] in payload["docs"]["locations"]

    plain = dashboard.build_payload([snapshot.collect(fake_fetch, ENV, 35, NOW)])
    assert plain["docs"]["configured"] is False and plain["docs"]["visitors"] == []
