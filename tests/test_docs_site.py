"""Validation tests for the static technical documentation landing page and SEO assets."""

from __future__ import annotations

import json
import posixpath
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


def test_quickstart_page_exists_and_is_in_sitemap() -> None:
    html = (SITE_DIR / "start.html").read_text(encoding="utf-8")
    assert 'lang="en"' in html
    assert 'rel="canonical"' in html
    assert "uvx fi-geo-mcp" in html or '"args": ["fi-geo-mcp"]' in html
    assert "start.html" in (SITE_DIR / "sitemap.xml").read_text(encoding="utf-8")
    assert "./start.html" in (SITE_DIR / "index.html").read_text(encoding="utf-8")


def _pages() -> dict[str, str]:
    """Every HTML page, keyed by its path under site/ (e.g. "fi/examples.html")."""
    return {
        path.relative_to(SITE_DIR).as_posix(): path.read_text(encoding="utf-8")
        for path in SITE_DIR.rglob("*.html")
    }


def test_internal_links_point_to_existing_anchors() -> None:
    pages = _pages()
    ids = {name: set(re.findall(r'\bid="([^"]+)"', html)) for name, html in pages.items()}
    for name, html in pages.items():
        folder = posixpath.dirname(name)
        for href in re.findall(r'href="([^"]+)"', html):
            if href.startswith("#"):
                assert href[1:] in ids[name], f"{name}: broken link {href}"
                continue
            if not href.startswith(("./", "../")) or "/assets/" in href:
                continue
            path, _, anchor = href.partition("#")
            target = posixpath.normpath(posixpath.join(folder, path))
            if path.endswith("/") or target in (".", ""):
                target = posixpath.join(target, "index.html").removeprefix("./")
            if not target.endswith(".html"):
                continue
            assert target in pages, f"{name}: missing page {href}"
            if anchor:
                assert anchor in ids[target], f"{name}: broken link {href}"


NOT_INDEXED = {"404.html"}
SITE_URL = "https://david-adegbola.github.io/fi-geo-mcp/"


def test_every_page_is_in_the_sitemap() -> None:
    sitemap = (SITE_DIR / "sitemap.xml").read_text(encoding="utf-8")
    for name in _pages():
        loc = name.removesuffix("index.html")
        if name in NOT_INDEXED:
            assert f"/fi-geo-mcp/{loc}</loc>" not in sitemap, name
            continue
        assert f"/fi-geo-mcp/{loc}</loc>" in sitemap, name


def test_404_page_works_at_any_depth_and_stays_out_of_search() -> None:
    pages = _pages()
    html = pages["404.html"]
    assert '<meta name="robots" content="noindex">' in html
    assert 'rel="canonical"' not in html
    assert "CC BY 4.0" in html
    # GitHub Pages serves 404.html at the missing path (e.g. /fi-geo-mcp/fi/a/b), so a
    # relative URL would resolve against that path and break: every href/src is absolute.
    urls = re.findall(r'(?:href|src)="([^"]+)"', html)
    for url in urls:
        assert url.startswith(("https://", "#")), f"relative URL in 404.html: {url}"
    # Absolute links into the site must still point at real pages and anchors.
    ids = {name: set(re.findall(r'\bid="([^"]+)"', page)) for name, page in pages.items()}
    for url in urls:
        if not url.startswith(SITE_URL):
            continue
        path, _, anchor = url.removeprefix(SITE_URL).partition("#")
        if path.endswith(("styles.css", ".svg", ".png")):
            assert (SITE_DIR / path).is_file(), url
            continue
        target = path + "index.html" if path == "" or path.endswith("/") else path
        assert target in pages, f"404.html: missing page {url}"
        if anchor:
            assert anchor in ids[target], f"404.html: broken anchor {url}"


def test_translated_pages_declare_language_and_link_back() -> None:
    pages = _pages()
    for lang in ("fi", "sv"):
        for page in ("index.html", "examples.html"):
            html = pages[f"{lang}/{page}"]
            assert f'<html lang="{lang}">' in html
            english = pages[page]
            loc = f"{lang}/{page.removesuffix('index.html')}"
            # hreflang must be reciprocal: each version lists all the others.
            for other in (html, english):
                assert (
                    f'hreflang="{lang}" href="https://david-adegbola.github.io/fi-geo-mcp/{loc}"'
                    in other
                )
                assert 'hreflang="x-default"' in other


def test_goatcounter_is_added_at_deploy_only_and_pinned() -> None:
    # Committed pages carry no counter; pages.yml adds it when vars.GOATCOUNTER_CODE is set,
    # so a fork or a preview never counts into this site's account by accident.
    for name, html in _pages().items():
        assert "goatcounter" not in html.replace("www.goatcounter.com/", ""), name
    workflow = (SITE_DIR.parent / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8")
    assert "if: vars.GOATCOUNTER_CODE != ''" in workflow
    assert "^[a-z0-9-]{2,50}$" in workflow  # the code is validated before it reaches HTML
    assert re.search(r'src=\\"https://gc\.zgo\.at/count\.v\d+\.js\\"', workflow)
    assert 'integrity=\\"sha384-' in workflow
    limits = _pages()["limits.html"]
    assert "GoatCounter" in limits and re.search(r"sets no\s+cookies", limits)
