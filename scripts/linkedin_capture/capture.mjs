// Renders three LinkedIn images from the real site: its stylesheet, header, fonts and
// components (.ex-question, .ex-calls, .facts, .ex-map). Every figure comes from the
// recorded Koli example, so the images always match a real run.
import { mkdir, readFile, stat } from "node:fs/promises";
import path from "node:path";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright";

const workspace = process.env.WORKSPACE_ROOT ?? "/workspace";
const outputDir = process.env.OUTPUT_DIR ?? "/output";
const siteUrl = (page) => pathToFileURL(path.join(workspace, "site", page)).href;

// 1080×720 CSS pixels at 2× gives a sharp 2160×1440 (3:2) image. At this width the site
// shows its full desktop layout, and its 16 px body text stays readable in the feed.
const VIEWPORT = { width: 1080, height: 720 };
const SCALE = 2;

const recording = JSON.parse(
  await readFile(path.join(workspace, "examples/recordings/forest-check-koli.json"), "utf8"),
);
const steps = Object.fromEntries(recording.steps.map((step) => [step.tool, step]));
const forest = steps.query_forest_stands_fi.result;
const habitats = steps.query_key_habitats_fi.result;
const notices = steps.query_harvest_notices_fi.result;
const { server_version: serverVersion, retrieved_at: retrievedAt } = forest.provenance;

const volumes = forest.stands.map((stand) => stand.volume_m3_per_ha).sort((a, b) => a - b);
// Same rule as the examples page (docs_gen.py): the upper middle value.
const medianVolume = volumes[Math.floor(volumes.length / 2)];
const standArea = forest.stands.reduce((total, stand) => total + stand.area_ha, 0);
const habitatArea = habitats.habitats.reduce((total, habitat) => total + habitat.area_ha, 0);
const noticesInForce = notices.notices.filter((notice) => notice.in_force).length;
const noticeCount = `${notices.count}${notices.truncated ? "+" : ""}`;

function escapeHtml(value) {
  const entities = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  return String(value).replace(/[&<>"']/g, (character) => entities[character]);
}

const number = (value, digits = 0) =>
  new Intl.NumberFormat("en-GB", {
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  }).format(value);

const volumeRange = `${number(volumes[0])}–${number(volumes.at(-1))}`;
const recordedLine = `Recorded ${retrievedAt.slice(0, 10)} with fi-geo-mcp ${serverVersion}, no API key.`;

// Layout glue only: every colour, size and radius comes from styles.css tokens.
const CARD_CSS = `
  html, body { overflow: hidden; }
  .skip-link, .site-footer { display: none !important; }
  main { display: grid; align-content: center; }
  .card { padding-block: var(--space-3); }
  .card .eyebrow { margin-block-end: 0.25rem; }
  .card .ex-question { margin-block: var(--space-1) var(--space-2); }
  .card-grid {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
    gap: var(--space-3);
    align-items: start;
  }
  .card h3 { margin-block-start: 0; }
  .card .ex-calls { margin: 0; padding-inline-start: 1.25rem; }
  .card .facts {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    margin: 0;
    padding: 0;
    border: 0;
  }
  .card .muted { margin-block: var(--space-2) 0; font-size: var(--text-sm); }
  .map-grid { grid-template-columns: minmax(0, 1.1fr) minmax(0, 0.9fr); align-items: center; }
  .map-grid .ex-map { margin: 0; }
  .map-grid .ex-map img { max-height: 500px; width: auto; }
  .map-grid .facts { grid-template-columns: minmax(0, 1fr); }
`;

function exampleMain() {
  const calls = recording.steps
    .map(
      (step) => `
        <li><code>${escapeHtml(step.tool)}</code>
          <code class="args">${escapeHtml(JSON.stringify(step.arguments).replaceAll(",", ", ").replaceAll(":", ": "))}</code></li>`,
    )
    .join("");
  return `
    <section class="card">
      <div class="container">
        <p class="eyebrow">Recorded example · real tool calls</p>
        <h2>Forest check near Koli</h2>
        <blockquote class="ex-question"><p><strong>You ask:</strong> ${escapeHtml(recording.question)}</p></blockquote>
        <div class="card-grid">
          <div>
            <h3>The assistant calls</h3>
            <ol class="ex-calls">${calls}</ol>
          </div>
          <div>
            <h3>What the data says</h3>
            <ul class="facts">
              <li><strong>${forest.count} forest stands</strong><span>${number(standArea, 1)} ha within 500 m</span></li>
              <li><strong>${volumeRange} m³/ha</strong><span>Stand volume, median ${number(medianVolume)}</span></li>
              <li><strong>${habitats.count} key habitats</strong><span>${number(habitatArea, 1)} ha within 1 km</span></li>
              <li><strong>${noticeCount} harvest notices</strong><span>Within 1 km, ${noticesInForce} of those listed in force. A notice is an intention to cut, not proof of cutting.</span></li>
            </ul>
          </div>
        </div>
        <p class="muted">${escapeHtml(recordedLine)} Data: Finnish Forest Centre (Metsäkeskus) and Luke MS-NFI 2023, CC BY 4.0.</p>
      </div>
    </section>`;
}

function mapMain() {
  return `
    <section class="card">
      <div class="container card-grid map-grid">
        <figure class="ex-map">
          <img src="${siteUrl("examples/forest-check-koli.svg")}" alt="">
          <figcaption>Drawn by <code>render_map_fi</code> from the recorded answers.</figcaption>
        </figure>
        <div>
          <p class="eyebrow">Map output · ETRS-TM35FIN (EPSG:3067)</p>
          <h2>Forest stands near Koli</h2>
          <p class="lead">Each point is a stand's centre, labelled with its volume. Stands that reach into the 500&nbsp;m circle are included, so some centres sit just outside it.</p>
          <ul class="facts">
            <li><strong>${forest.count} forest stands</strong><span>${number(standArea, 1)} ha in total</span></li>
            <li><strong>${volumeRange} m³/ha</strong><span>Stand volume, median ${number(medianVolume)}</span></li>
          </ul>
          <p class="muted">${escapeHtml(recordedLine)} Data: Finnish Forest Centre (Metsäkeskus), CC BY 4.0.</p>
        </div>
      </div>
    </section>`;
}

async function assertFonts(page) {
  // A font that is really installed measures differently from the fallback it names.
  const missing = await page.evaluate(async () => {
    await document.fonts.ready;
    const context = document.createElement("canvas").getContext("2d");
    const width = (font) => {
      context.font = font;
      return context.measureText("Finnish open spatial data 0123456789").width;
    };
    return [
      ["Inter", "serif"],
      ["IBM Plex Mono", "serif"],
    ]
      .filter(([family, fallback]) => width(`16px "${family}", ${fallback}`) === width(`16px ${fallback}`))
      .map(([family]) => family);
  });
  if (missing.length) throw new Error(`Fonts not installed: ${missing.join(", ")}`);
}

async function assertFits(page, label, selector) {
  const problem = await page.evaluate((target) => {
    const element = document.querySelector(target);
    if (!element) return `${target} is missing`;
    const rect = element.getBoundingClientRect();
    if (rect.bottom > innerHeight + 1 || rect.right > innerWidth + 1) {
      return `${target} ends at ${Math.round(rect.right)}×${Math.round(rect.bottom)}`;
    }
    const clipped = [...element.querySelectorAll("*")].find((child) => {
      const box = child.getBoundingClientRect();
      return box.width > 0 && (box.bottom > innerHeight + 1 || box.right > innerWidth + 1);
    });
    return clipped ? `${clipped.tagName.toLowerCase()} runs past the frame` : null;
  }, selector);
  if (problem) throw new Error(`${label}: ${problem} (frame ${VIEWPORT.width}×${VIEWPORT.height})`);
}

async function verifyPng(filename) {
  const imagePath = path.join(outputDir, filename);
  const [image, fileStats] = await Promise.all([readFile(imagePath), stat(imagePath)]);
  const width = image.readUInt32BE(16);
  const height = image.readUInt32BE(20);
  const expected = [VIEWPORT.width * SCALE, VIEWPORT.height * SCALE];
  if (image.subarray(1, 4).toString() !== "PNG" || width !== expected[0] || height !== expected[1]) {
    throw new Error(`${filename} is ${width}×${height}; expected a ${expected.join("×")} PNG`);
  }
  console.log(`${imagePath}: ${width}×${height}, ${fileStats.size} bytes`);
}

async function capture(context, { file, page: sitePage, main, fits }) {
  const page = await context.newPage();
  await page.goto(siteUrl(sitePage), { waitUntil: "load" });
  if (main) {
    await page.addStyleTag({ content: CARD_CSS });
    await page.evaluate((html) => {
      document.querySelector("main").innerHTML = html;
    }, main);
    await page.evaluate(() => {
      const header = document.querySelector(".site-header").offsetHeight;
      document.querySelector("main").style.minHeight = `${innerHeight - header}px`;
    });
    await page.waitForFunction(() => [...document.images].every((image) => image.complete));
  }
  await assertFonts(page);
  await assertFits(page, file, fits);
  await page.screenshot({ path: path.join(outputDir, file), animations: "disabled" });
  await verifyPng(file);
}

await mkdir(outputDir, { recursive: true });
const browser = await chromium.launch({ headless: true });
const context = await browser.newContext({
  viewport: VIEWPORT,
  deviceScaleFactor: SCALE,
  colorScheme: "light",
  reducedMotion: "reduce",
});

try {
  // The landing page as a visitor sees it: header, hero and install card, unchanged.
  await capture(context, { file: "01-hero.png", page: "index.html", fits: ".hero-copy .hero-actions" });
  await capture(context, { file: "02-example-run.png", page: "examples.html", main: exampleMain(), fits: ".card" });
  await capture(context, { file: "03-map-output.png", page: "examples.html", main: mapMain(), fits: ".card" });
} finally {
  await context.close();
  await browser.close();
}
