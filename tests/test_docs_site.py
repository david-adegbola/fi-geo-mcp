"""Validation tests for the static technical documentation landing page and SEO assets."""

from __future__ import annotations

import json
import re
from pathlib import Path

SITE_DIR = Path(__file__).resolve().parent.parent / "site"


def test_docs_site_required_files_and_png_assets_exist() -> None:
    required = [
        SITE_DIR / "index.html",
        SITE_DIR / "styles.css",
        SITE_DIR / "robots.txt",
        SITE_DIR / "sitemap.xml",
        SITE_DIR / "site.webmanifest",
        SITE_DIR / "assets" / "favicon.svg",
        SITE_DIR / "assets" / "favicon-32x32.png",
        SITE_DIR / "assets" / "apple-touch-icon.png",
        SITE_DIR / "assets" / "og-image.png",
    ]
    for path in required:
        assert path.exists(), f"Missing docs site file: {path}"
        assert path.stat().st_size > 0, f"Empty docs site file: {path}"

    # Verify PNG magic bytes and < 1 MB size cap for og-image.png
    for png_name in ("favicon-32x32.png", "apple-touch-icon.png", "og-image.png"):
        data = (SITE_DIR / "assets" / png_name).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{png_name} is not a valid PNG"
        assert len(data) < 1_000_000, f"{png_name} exceeds 1 MB social preview limit"


def test_docs_site_seo_metadata_and_json_ld() -> None:
    html = (SITE_DIR / "index.html").read_text(encoding="utf-8")
    assert 'lang="en"' in html
    assert "localhost" not in html.lower()
    assert "example.com" not in html.lower()
    assert 'rel="canonical"' in html
    assert 'property="og:image"' in html
    assert ".png" in html
    assert 'name="twitter:card" content="summary_large_image"' in html
    assert "CC BY 4.0" in html

    match = re.search(
        r'<script type="application/ld\+json">\s*(\{.*?\})\s*</script>',
        html,
        re.DOTALL,
    )
    assert match is not None, "Missing JSON-LD script block"
    ld = json.loads(match.group(1))
    types = {item["@type"] for item in ld["@graph"]}
    assert {"WebSite", "SoftwareApplication"}.issubset(types)


def test_robots_and_sitemap_have_no_placeholders() -> None:
    robots = (SITE_DIR / "robots.txt").read_text(encoding="utf-8")
    sitemap = (SITE_DIR / "sitemap.xml").read_text(encoding="utf-8")
    assert "Sitemap: https://" in robots
    assert "localhost" not in robots and "example.com" not in robots
    assert "<loc>https://" in sitemap
    assert "localhost" not in sitemap and "example.com" not in sitemap
