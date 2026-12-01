// Genera la imagen de vista previa (Open Graph) de Basyss: public/assets/images/og-basyss.png (1200x630).
// Uso, desde frontend/: node scripts/og-image.mjs
// Usa el Chromium de Playwright y la fuente y los colores del sistema de diseño (DESIGN.md).

import { readFileSync } from "node:fs"
import { dirname, join } from "node:path"
import { fileURLToPath } from "node:url"
import { chromium } from "@playwright/test"

const root = join(dirname(fileURLToPath(import.meta.url)), "..")
const font = readFileSync(
  join(
    root,
    "node_modules/@fontsource-variable/archivo/files/archivo-latin-wdth-normal.woff2",
  ),
).toString("base64")
const icon = readFileSync(
  join(root, "public/assets/images/basyss-icon.svg"),
  "utf8",
)

const html = `<!doctype html>
<html lang="es"><head><meta charset="utf-8"><style>
  @font-face { font-family: Archivo; src: url(data:font/woff2;base64,${font}) format("woff2");
    font-weight: 100 900; font-stretch: 62% 125%; }
  * { margin: 0; box-sizing: border-box; }
  body { width: 1200px; height: 630px; background: oklch(0.205 0.045 266); color: oklch(0.975 0.005 262);
    font-family: Archivo, sans-serif; display: flex; flex-direction: column; justify-content: space-between;
    padding: 72px 80px; overflow: hidden; position: relative; }
  .ball { position: absolute; right: -150px; top: 50%; transform: translateY(-50%); width: 560px; height: 560px; opacity: .95; }
  .brand { display: flex; align-items: center; gap: 20px; font-weight: 800; font-size: 44px; font-stretch: 72%; letter-spacing: .01em; }
  .brand svg { width: 56px; height: 56px; }
  .brand span { color: oklch(0.7 0.17 45); }
  h1 { font-weight: 800; font-stretch: 68%; font-size: 112px; line-height: .92; max-width: 720px; text-transform: uppercase; }
  p { font-size: 30px; color: oklch(0.8 0.02 262); max-width: 640px; line-height: 1.3; }
</style></head><body>
  <div class="ball">${icon}</div>
  <div class="brand">${icon}<div>Ba<span>syss</span></div></div>
  <h1>Fixture, tabla y resultados</h1>
  <p>Torneos de básquet de tu liga, para seguir y compartir.</p>
</body></html>`

const browser = await chromium.launch()
const page = await browser.newPage({ viewport: { width: 1200, height: 630 } })
await page.setContent(html)
await page.evaluate(() => document.fonts.ready)
await page.screenshot({
  path: join(root, "public/assets/images/og-basyss.png"),
})
await browser.close()
console.log("public/assets/images/og-basyss.png")
