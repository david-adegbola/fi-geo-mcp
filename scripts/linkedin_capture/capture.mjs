import { mkdir, readFile, stat, writeFile } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright";

const workspace = process.env.WORKSPACE_ROOT ?? "/workspace";
const outputDir = process.env.OUTPUT_DIR ?? "/output";
const recording = JSON.parse(
  await readFile(path.join(workspace, "examples/recordings/forest-check-koli.json"), "utf8"),
);
const svg = await readFile(
  path.join(workspace, "examples/recordings/forest-check-koli.svg"),
  "utf8",
);
const steps = Object.fromEntries(recording.steps.map((step) => [step.tool, step]));
const forest = steps.query_forest_stands_fi.result;
const inventory = steps.get_forest_inventory_fi.result;
const habitats = steps.query_key_habitats_fi.result;
const notices = steps.query_harvest_notices_fi.result;
const volumes = forest.stands.map((stand) => stand.volume_m3_per_ha).sort((a, b) => a - b);
const centre = forest.search_area.centre;
const serverVersion = forest.provenance.server_version;
const captureNames = ["01-hero.png", "02-example-run.png", "03-map-output.png"];

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => {
    const entities = {
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    };
    return entities[character];
  });
}

function formatNumber(value, digits = 0) {
  return new Intl.NumberFormat("en-US", {
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  }).format(value);
}

function callDetail(step) {
  const { around, limit, x, y } = step.arguments;
  if (around) {
    return `${around.radius_m} m radius${limit ? ` · limit ${limit}` : ""}`;
  }
  return `Point ${x}° E, ${y}° N`;
}

function renderCalls() {
  return recording.steps
    .map(
      (step, index) => `
        <li class="call">
          <span class="call-index">0${index + 1}</span>
          <span class="call-body">
            <code>${escapeHtml(step.tool)}</code>
            <small>${escapeHtml(callDetail(step))}</small>
          </span>
        </li>`,
    )
    .join("");
}

function renderExample() {
  const low = Math.round(volumes[0]);
  const high = Math.round(volumes.at(-1));
  const area = forest.stands.reduce((total, stand) => total + stand.area_ha, 0);
  const inForce = notices.notices.filter((notice) => notice.in_force).length;
  const noticeCount = `${notices.count}${notices.truncated ? "+" : ""}`;
  const noticeNote =
    inForce === notices.notices.length ? "in force within 1 km" : `within 1 km · ${inForce} in force`;
  const attribution = [
    "Finnish Forest Centre (Metsäkeskus) · CC BY 4.0",
    "Luke MS-NFI 2023 · CC BY 4.0",
  ];

  return `<!doctype html>
    <html lang="en">
      <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
          * { box-sizing: border-box; }
          html, body { width: 100%; height: 100%; margin: 0; overflow: hidden; }
          body {
            background: #e9efed;
            color: #0b1f33;
            font: 12px/1.35 Inter, "Segoe UI", Arial, sans-serif;
            -webkit-font-smoothing: antialiased;
          }
          .canvas { width: 600px; height: 400px; padding: 14px; }
          .card {
            height: 100%;
            padding: 13px 15px 11px;
            display: grid;
            grid-template-rows: auto auto 1fr auto;
            gap: 8px;
            background: #fff;
            border: 1px solid #d5dfdc;
            border-radius: 14px;
            box-shadow: 0 8px 26px rgb(11 31 51 / 8%);
          }
          .topline, .title-row, .crs-line, .attribution {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
          }
          .topline { color: #426174; font: 700 8.5px/1.2 ui-monospace, monospace; letter-spacing: .08em; }
          .brand { display: flex; align-items: center; gap: 7px; }
          .mark {
            width: 13px; height: 13px; border-radius: 3px;
            background: linear-gradient(#005288, #005288) center/100% 2px no-repeat,
              linear-gradient(#005288, #005288) 36% center/2px 100% no-repeat, #0b1f33;
          }
          .version { color: #657889; font-weight: 500; letter-spacing: 0; }
          h1 { margin: 0; font-size: 19px; line-height: 1.15; letter-spacing: -.025em; }
          .prompt {
            padding: 8px 10px;
            background: #f3f6f5;
            border-left: 3px solid #14533c;
            border-radius: 5px;
          }
          .label {
            margin: 0 0 3px;
            color: #587082;
            font: 700 8px/1.2 ui-monospace, monospace;
            letter-spacing: .08em;
            text-transform: uppercase;
          }
          .question { margin: 0; font-size: 11px; line-height: 1.35; }
          .columns { min-height: 0; display: grid; grid-template-columns: 1.05fr .95fr; gap: 11px; }
          .calls, .response { min-width: 0; }
          .calls h2, .response h2 {
            margin: 0 0 5px;
            color: #426174;
            font: 700 8px/1.2 ui-monospace, monospace;
            letter-spacing: .08em;
            text-transform: uppercase;
          }
          ol { list-style: none; padding: 0; margin: 0; }
          .call {
            min-height: 31px;
            display: flex;
            align-items: center;
            gap: 7px;
            border-bottom: 1px solid #edf1f0;
          }
          .call:last-child { border-bottom: 0; }
          .call-index { color: #8394a0; font: 700 8px ui-monospace, monospace; }
          .call-body { min-width: 0; display: grid; gap: 1px; }
          .call code { color: #003a61; font: 700 10px/1.2 ui-monospace, monospace; }
          .call small { color: #667b89; font-size: 8.5px; }
          .metrics { display: grid; grid-template-columns: 1fr 1fr; gap: 5px; }
          .metric {
            min-height: 40px;
            padding: 6px 7px;
            border: 1px solid #e1e8e5;
            border-radius: 6px;
            background: #fbfcfb;
          }
          .metric strong { display: block; color: #14533c; font-size: 15px; line-height: 1.15; }
          .metric span { display: block; margin-top: 2px; color: #536978; font-size: 8.5px; line-height: 1.2; }
          .crs { margin-top: 6px; padding-top: 5px; border-top: 1px solid #edf1f0; }
          .crs-line { justify-content: flex-start; margin: 2px 0; gap: 6px; }
          .crs-line b { width: 60px; color: #005288; font: 700 8.5px ui-monospace, monospace; }
          .crs-line code { color: #334e5d; font: 8.5px ui-monospace, monospace; }
          .caveat { margin: 5px 0 0; color: #667b89; font-size: 8.5px; line-height: 1.25; }
          .footer { padding-top: 5px; border-top: 1px solid #e7ecea; }
          .attribution { justify-content: flex-start; color: #536978; font-size: 8px; line-height: 1.3; }
          .disclaimer { margin: 2px 0 0; color: #748591; font-size: 8px; }
        </style>
      </head>
      <body>
        <main class="canvas">
          <article class="card">
            <header>
              <div class="topline">
                <span class="brand"><i class="mark"></i> fi-geo-mcp <span class="version">RECORDED · v${escapeHtml(serverVersion)} · NO API KEY</span></span>
                <span>KOLI · NORTH KARELIA</span>
              </div>
              <h1>${escapeHtml(recording.title)}</h1>
            </header>
            <section class="prompt">
              <p class="label">The question</p>
              <p class="question">${escapeHtml(recording.question)}</p>
            </section>
            <div class="columns">
              <section class="calls">
                <h2>Assistant tool calls</h2>
                <ol>${renderCalls()}</ol>
              </section>
              <section class="response">
                <h2>Structured response</h2>
                <div class="metrics">
                  <div class="metric"><strong>${forest.count}</strong><span>forest stands · ${formatNumber(area, 1)} ha</span></div>
                  <div class="metric"><strong>${low}–${high}</strong><span>m³/ha stand volume</span></div>
                  <div class="metric"><strong>${habitats.count}</strong><span>key habitats within 1 km</span></div>
                  <div class="metric"><strong>${noticeCount}</strong><span>harvest notices ${noticeNote}</span></div>
                </div>
                <div class="crs">
                  <p class="label">Search centre · two coordinate systems</p>
                  <p class="crs-line"><b>EPSG:4326</b><code>${centre.wgs84.lon.toFixed(4)}° E · ${centre.wgs84.lat.toFixed(4)}° N</code></p>
                  <p class="crs-line"><b>EPSG:3067</b><code>${formatNumber(centre.etrs_tm35fin.easting)} E · ${formatNumber(centre.etrs_tm35fin.northing)} N m</code></p>
                </div>
                <p class="caveat">MS-NFI 2023: ${formatNumber(inventory.volume_m3_ha.total, 0)} m³/ha (indicative satellite estimate; compare with stand data).</p>
              </section>
            </div>
            <footer class="footer">
              <div class="attribution"><span class="label">Attribution</span>${attribution.map(escapeHtml).join(" <span>·</span> ")}</div>
              <p class="disclaimer">Harvest notices record an intention to cut, not proof that cutting has occurred.</p>
            </footer>
          </article>
        </main>
      </body>
    </html>`;
}

function renderMap() {
  const mapMarkup = svg.replace(/^\s*<\?xml[^?]*\?>\s*/, "");
  const area = forest.stands.reduce((total, stand) => total + stand.area_ha, 0);
  return `<!doctype html>
    <html lang="en">
      <head>
        <meta charset="utf-8">
        <meta name="viewport" content="width=device-width, initial-scale=1">
        <style>
          * { box-sizing: border-box; }
          html, body { width: 100%; height: 100%; margin: 0; overflow: hidden; }
          body {
            background: #e9efed;
            color: #0b1f33;
            font: 12px/1.4 Inter, "Segoe UI", Arial, sans-serif;
            -webkit-font-smoothing: antialiased;
          }
          .canvas { width: 600px; height: 400px; padding: 14px; }
          .card {
            height: 100%;
            padding: 12px 14px;
            display: grid;
            grid-template-rows: auto 1fr auto;
            gap: 8px;
            background: #fff;
            border: 1px solid #d5dfdc;
            border-radius: 14px;
            box-shadow: 0 8px 26px rgb(11 31 51 / 8%);
          }
          .topline, .footer { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
          .topline { color: #426174; font: 700 8px ui-monospace, monospace; letter-spacing: .08em; }
          .content { min-height: 0; display: grid; grid-template-columns: 1.15fr .85fr; gap: 12px; align-items: center; }
          .map {
            padding: 5px;
            display: grid;
            place-items: center;
            background: #f7f8f5;
            border: 1px solid #e1e8e5;
            border-radius: 8px;
          }
          .map svg { display: block; width: 100%; height: auto; max-height: 278px; }
          .details { padding: 4px 2px; }
          .eyebrow { margin: 0 0 5px; color: #14533c; font: 700 8px ui-monospace, monospace; letter-spacing: .09em; }
          h1 { margin: 0 0 7px; font-size: 17px; line-height: 1.15; letter-spacing: -.02em; }
          .summary { margin: 0 0 9px; color: #526a79; font-size: 10px; }
          .stat { display: flex; align-items: baseline; gap: 6px; margin: 4px 0; }
          .stat strong { color: #14533c; font-size: 15px; }
          .stat span { color: #536978; font-size: 9.5px; }
          .chip {
            display: inline-block; margin-top: 8px; padding: 4px 7px;
            color: #003a61; background: #eaf2f8; border: 1px solid #d4e4ef;
            border-radius: 99px; font: 700 8px ui-monospace, monospace;
          }
          .footer { padding-top: 5px; border-top: 1px solid #e7ecea; color: #536978; font-size: 8px; }
          .footer span:last-child { color: #748591; text-align: right; }
        </style>
      </head>
      <body>
        <main class="canvas">
          <article class="card">
            <header class="topline"><span>MAP OUTPUT · RECORDED KOLI EXAMPLE</span><span>fi-geo-mcp · render_map_fi</span></header>
            <div class="content">
              <div class="map">${mapMarkup}</div>
              <section class="details">
                <p class="eyebrow">OPEN FOREST DATA</p>
                <h1>Forest stands near Koli</h1>
                <p class="summary">Each point is a stand's centre. Stands that reach into the 500 m circle are included, so some centres sit outside it.</p>
                <p class="stat"><strong>${forest.count}</strong><span>forest stands</span></p>
                <p class="stat"><strong>${Math.round(volumes[0])}–${Math.round(volumes.at(-1))}</strong><span>m³/ha stand volume</span></p>
                <p class="stat"><strong>${formatNumber(area, 1)}</strong><span>ha of mapped stands</span></p>
                <span class="chip">ETRS-TM35FIN · EPSG:3067</span>
              </section>
            </div>
            <footer class="footer">
              <span>Finnish Forest Centre (Metsäkeskus) · CC BY 4.0</span>
              <span>SVG from render_map_fi, as recorded</span>
            </footer>
          </article>
        </main>
      </body>
    </html>`;
}

async function assertNoOverflow(page, label) {
  const dimensions = await page.evaluate(() => {
    const viewport = { width: innerWidth, height: innerHeight };
    const documentSize = {
      width: document.documentElement.scrollWidth,
      height: document.documentElement.scrollHeight,
    };
    const outOfBounds = [...document.body.querySelectorAll("*")]
      .filter((element) => {
        const style = getComputedStyle(element);
        if (style.display === "none" || style.visibility === "hidden") return false;
        const rect = element.getBoundingClientRect();
        return (
          rect.left < -1 ||
          rect.top < -1 ||
          rect.right > viewport.width + 1 ||
          rect.bottom > viewport.height + 1
        );
      })
      .slice(0, 5)
      .map((element) => {
        const rect = element.getBoundingClientRect();
        const classes = String(element.className).trim().split(/\s+/).filter(Boolean);
        const name = [element.tagName.toLowerCase(), ...classes].join(".");
        const box = [rect.left, rect.top, rect.right, rect.bottom].map(Math.round).join(",");
        return `${name} [${box}]`;
      });
    return { viewport, document: documentSize, outOfBounds };
  });
  if (
    dimensions.document.width > dimensions.viewport.width ||
    dimensions.document.height > dimensions.viewport.height ||
    dimensions.outOfBounds.length > 0
  ) {
    throw new Error(`${label} content exceeds its viewport: ${JSON.stringify(dimensions)}`);
  }
}

async function verifyPng(filename) {
  const imagePath = path.join(outputDir, filename);
  const [image, fileStats] = await Promise.all([readFile(imagePath), stat(imagePath)]);
  const width = image.readUInt32BE(16);
  const height = image.readUInt32BE(20);
  if (image.subarray(1, 4).toString() !== "PNG" || fileStats.size === 0) {
    throw new Error(`${filename} is not a non-empty PNG`);
  }
  if (width !== 1200 || height !== 800) {
    throw new Error(`${filename} has dimensions ${width}×${height}; expected 1200×800`);
  }
  console.log(`${imagePath}: ${width}×${height}, ${fileStats.size} bytes`);
}

await mkdir(outputDir, { recursive: true });
const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({
  viewport: { width: 600, height: 400 },
  deviceScaleFactor: 2,
  colorScheme: "light",
});

try {
  const heroPage = await context.newPage();
  await heroPage.goto(
    pathToFileURL(path.join(workspace, "site/index.html")).href,
    { waitUntil: "load" },
  );
  await heroPage.addStyleTag({
    content: `
      html, body { width: 100%; height: 100%; overflow: hidden !important; }
      .skip-link, .site-header, main > :not(.hero), .hero > :not(.hero-grid), footer, .install-card,
      .copy-btn {
        display: none !important;
      }
      main { height: 100%; }
      .hero {
        height: 100%;
        min-height: 0;
        padding: 16px 22px !important;
        display: grid;
        align-content: center;
      }
      .hero .container { width: 100%; margin: 0; }
      .hero .hero-grid { display: block; }
      .hero-copy { max-width: none; }
      .hero .eyebrow { margin-bottom: 5px; font-size: 9px; }
      .hero h1 { margin-bottom: 6px; font-size: 26px !important; line-height: 1.04; }
      .hero .lead { margin-bottom: 7px; font-size: 12px; line-height: 1.35; }
      .hero .keyless { padding: 6px 9px; font-size: 10px; line-height: 1.35; }
      .hero .hero-actions { gap: 6px; margin: 8px 0; }
      .hero .btn { min-height: 28px; padding: 4px 9px; font-size: 10px; }
      .hero .try-label { margin-bottom: 3px; font-size: 10px; }
      .hero .try-box { padding: 8px 10px; }
      .hero .try-box p { font-size: 11px; line-height: 1.35; }
    `,
  });
  await heroPage.evaluate(() => document.fonts.ready);
  await assertNoOverflow(heroPage, "hero");
  await heroPage.screenshot({
    path: path.join(outputDir, captureNames[0]),
    animations: "disabled",
  });

  const examplePage = await context.newPage();
  await examplePage.setContent(renderExample(), { waitUntil: "load" });
  await assertNoOverflow(examplePage, "example");
  await examplePage.screenshot({
    path: path.join(outputDir, captureNames[1]),
    animations: "disabled",
  });

  const mapPage = await context.newPage();
  await mapPage.setContent(renderMap(), { waitUntil: "load" });
  await assertNoOverflow(mapPage, "map");
  await mapPage.screenshot({
    path: path.join(outputDir, captureNames[2]),
    animations: "disabled",
  });

  for (const filename of captureNames) {
    await verifyPng(filename);
  }
} finally {
  await context.close();
  await browser.close();
}
