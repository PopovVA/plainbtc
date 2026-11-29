// Rasterize the official coin logos (assets/img/coins/<sym>.svg) to 256 px PNGs for the share cards
// (tools/make_price_card.py; Pillow cannot read SVG). Needs Playwright with Chromium:
//   node tools/make_coin_logos.js
// Sources and licences of the SVGs: assets/img/coins/credits.json.
const path = require("path");
const fs = require("fs");
const { chromium } = require("playwright");
const dir = path.join(__dirname, "..", "assets", "img", "coins");
(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 256, height: 256 } });
  for (const f of fs.readdirSync(dir).filter((x) => x.endsWith(".svg"))) {
    const svg = fs.readFileSync(path.join(dir, f), "utf8");
    await page.setContent(`<html><body style="margin:0;background:transparent"><img src="data:image/svg+xml;base64,${Buffer.from(svg).toString("base64")}" style="width:256px;height:256px;display:block"></body></html>`);
    await page.waitForFunction(() => document.images[0].complete);
    const out = path.join(dir, f.replace(/\.svg$/, ".png"));
    await page.screenshot({ path: out, omitBackground: true, clip: { x: 0, y: 0, width: 256, height: 256 } });
    console.log("wrote", path.relative(process.cwd(), out));
  }
  await browser.close();
})();
