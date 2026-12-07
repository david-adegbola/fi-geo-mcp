# Technical Documentation Landing Page & SEO Spec — `fi-geo-mcp`

A lightweight, zero-dependency static landing page (`site/`) for `fi-geo-mcp` technical documentation—deployable to GitHub Pages, Vercel, or Cloudflare Pages—with production-grade SEO indexing, cross-platform social link previews, and Schema.org structured data.

---

## 1. Architecture & File Layout (`site/`)

No frontend framework, bundler, or `node_modules` is introduced. The site is pure semantic HTML5 + CSS3 using semantic design tokens:

```text
site/
├── index.html                    # Single-page technical documentation landing page
├── styles.css                    # Semantic CSS custom properties (:root tokens) + responsive layout
├── robots.txt                    # Production crawl rules + Sitemap declaration
├── sitemap.xml                   # Absolute HTTPS URLs for public indexable pages
├── site.webmanifest              # Web app manifest (theme_color, icons)
└── assets/
    ├── og-image.png              # 1200×630 PNG (< 1 MB) social preview card (never SVG/WebP)
    ├── favicon.svg               # Vector favicon
    ├── favicon-32x32.png         # PNG fallback favicon for Google Search & legacy browsers
    └── apple-touch-icon.png      # 180×180 PNG for iOS/iPadOS
```

### Page Sections (`site/index.html`)
1. **Hero:** Project name (`fi-geo-mcp`), concise one-liner, quick copy-paste Docker `stdio` / `streamable-http` snippet, and links to GitHub repository & MCP spec.
2. **v1 MCP Tools & Resources:** Structured reference cards for `transform_coordinates`, `geocode_place_fi`, `reverse_geocode_fi`, `query_geographic_names_fi`, `fi-geo://crs/reference`, and `fi-geo://sources` (1:1 synced with `docs/API_SPEC.md`).
3. **Finnish CRS Quick Reference:** Side-by-side summary of `EPSG:3067` (ETRS-TM35FIN) vs `EPSG:4326` (WGS84) axis order and Finland bounds (synced with `docs/DOMAIN_TAXONOMY.md`).
4. **Docker-Only Quickstart:** `.env` setup (`NLS_API_KEY` via NLS OmaTili), `make build`, `make check`, and Claude Desktop / Cursor MCP config snippet.
5. **v2 Roadmap:** Planned Metsäkeskus (forestry) and SYKE (environmental) extensions.
6. **Footer & Mandatory Attribution:** MIT software license + mandatory `CC BY 4.0` attribution to the National Land Survey of Finland (Maanmittauslaitos) per `docs/COMPLIANCE_LEGAL.md`.

### Design Tokens (`site/styles.css`)
- Define all colors, typography, spacing, and radii as CSS custom properties in `:root` (no raw hex values inside component rules).
- Maintain WCAG AA contrast (`>= 4.5:1` for body text, `>= 3:1` for large headings/UI controls) and clean responsive layout down to `320px` width.
- Match `<meta name="theme-color">` to the primary background/brand token.

---

## 2. Environment & Domain Safety

- **Canonical Base URL:** Configured via `DOCS_SITE_URL` (in `.env` / CI deploy settings, e.g., `https://<org>.github.io/fi-geo-mcp` or custom HTTPS domain).
- **Zero Placeholder URLs:** Never ship `localhost`, `127.0.0.1`, or `example.com` in production `canonical`, `og:url`, `og:image`, `robots.txt`, or `sitemap.xml`.
- **Non-Production Noindex:** Preview/staging deployments MUST emit `X-Robots-Tag: noindex, nofollow` (or `<meta name="robots" content="noindex, nofollow">` + `Disallow: /` in `robots.txt`).

---

## 3. Core Metadata, Open Graph, X Cards & Icons

Every indexable page in `site/` MUST include:
- `<html lang="en">`
- Unique `<title>`: `fi-geo-mcp — Finland Open-Data Spatial MCP Server`
- Unique `<meta name="description">` (120–160 characters) describing Finnish NLS spatial data, `EPSG:3067`/`EPSG:4326` CRS tools, and Dockerized Python MCP server.
- Absolute HTTPS `<link rel="canonical" href="<DOCS_SITE_URL>/">` (no query parameters).
- `<meta name="theme-color" content="...">` matching `styles.css`.
- **Open Graph:** `og:type` (`website`), `og:site_name` (`fi-geo-mcp`), `og:locale` (`en_US`), `og:title`, `og:description`, `og:url` (absolute HTTPS), `og:image` (absolute HTTPS to `assets/og-image.png`), `og:image:type` (`image/png`), `og:image:width` (`1200`), `og:image:height` (`630`), `og:image:alt`.
- **X / Twitter Cards:** `twitter:card` (`summary_large_image`), `twitter:title`, `twitter:description`, `twitter:image` (absolute HTTPS). Include `twitter:site` / `twitter:creator` only if real handles exist.
- **Image Compatibility Rule:** `og:image` MUST be a real `.png` or `.jpg` (`1200×630`, `< 1 MB`) for LinkedIn, Slack, WhatsApp, Discord, and iMessage compatibility. Never use `.svg` or `.webp` for `og:image`.
- **Icons:** `favicon.svg`, `favicon-32x32.png`, `apple-touch-icon.png` (`180×180`), and `site.webmanifest`.

---

## 4. Crawling (`robots.txt` & `sitemap.xml`)

- **`site/robots.txt`:**
  ```text
  User-agent: *
  Allow: /

  Sitemap: <DOCS_SITE_URL>/sitemap.xml
  ```
- **`site/sitemap.xml`:**
  - Contains only public, indexable absolute HTTPS URLs (`<DOCS_SITE_URL>/`, plus any future documentation subpages).
  - Excludes drafts, noindex routes, redirects, and empty placeholder sections.

---

## 5. Structured Data (JSON-LD)

Embed a single valid `<script type="application/ld+json">` block in `site/index.html` using `@graph` with:
- **`WebSite`:** `name`, `url`, `description`, `inLanguage` (`en`).
- **`SoftwareApplication`:** `name` (`fi-geo-mcp`), `applicationCategory` (`DeveloperApplication`), `operatingSystem` (`Linux, macOS, Windows (Docker)`), `programmingLanguage` (`Python`), `license` (`https://opensource.org/licenses/MIT`), `codeRepository` (real GitHub URL), `url` (`<DOCS_SITE_URL>/`).
- **Accuracy Rule:** Never invent ratings, review counts, pricing tiers, founding dates, or download metrics that do not exist in the repository.

---

## 6. Verification & Post-Deploy Checklist

Before publishing `site/`:
1. Verify `og-image.png`, `favicon-32x32.png`, `apple-touch-icon.png`, and `site.webmanifest` exist under `site/` and resolve to absolute HTTPS URLs.
2. Validate `robots.txt`, `sitemap.xml`, and JSON-LD syntax with zero `localhost` / `example.com` placeholders.
3. Confirm `CC BY 4.0` NLS attribution is visible in the footer.
4. **One-time post-deploy checks:**
   - Verify HTTPS canonical redirect (`http -> https`, `www` vs apex).
   - Refresh social preview caches via LinkedIn Post Inspector, X Card Validator, and WhatsApp/Slack share test.
   - Submit `<DOCS_SITE_URL>/sitemap.xml` to Google Search Console and Bing Webmaster Tools.
