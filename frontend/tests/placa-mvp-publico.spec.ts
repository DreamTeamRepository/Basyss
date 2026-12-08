import { readFile, writeFile } from "node:fs/promises"
import path from "node:path"
import { expect, type Page, test } from "@playwright/test"
import { createPublicMvpGame } from "./utils/publicMvp.ts"

// E12.6: con la votación del MVP del público cerrada, cualquiera genera la placa del
// ganador en historia y en post. Si ganó un menor, no hay placa.

const evidenceDir = process.env.EVIDENCE_DIR

test.use({ storageState: { cookies: [], origins: [] } })
test.describe.configure({ timeout: 120_000 })
const loading = { timeout: 15_000 }

/** El ancho y el alto de un PNG, leídos de su cabecera (IHDR). */
function pngSize(buffer: Buffer) {
  expect(buffer.subarray(1, 4).toString("ascii")).toBe("PNG")
  expect(buffer.subarray(12, 16).toString("ascii")).toBe("IHDR")
  return { width: buffer.readUInt32BE(16), height: buffer.readUInt32BE(20) }
}

const SIZES = {
  Historia: { width: 1080, height: 1920 },
  Post: { width: 1080, height: 1350 },
} as const

const BUTTON = "Compartir placa del MVP del público"

async function downloadPlaca(page: Page, format: keyof typeof SIZES) {
  const dialog = page.getByRole("dialog", { name: "Placa del MVP del público" })
  if (!(await dialog.isVisible()))
    await page.getByRole("button", { name: BUTTON }).click()
  await expect(dialog).toBeVisible()
  await dialog.getByRole("radio", { name: new RegExp(format) }).check()
  const preview = dialog.getByRole("img", {
    name: new RegExp(`formato ${format.toLowerCase()}`),
  })
  await expect(preview).toBeVisible({ timeout: 20_000 })
  await expect(preview).toHaveAccessibleName(
    /Lucas Ferreyra.*vs\. Tiro y Gimnasia\. 2 votos de 3$/,
  )
  const download = page.waitForEvent("download")
  await dialog.getByRole("button", { name: "Descargar placa" }).click()
  const file = await download
  const name = `mvp-publico-lucas-ferreyra-${format.toLowerCase()}.png`
  expect(file.suggestedFilename()).toBe(name)
  const body = await readFile(await file.path())
  expect(pngSize(body)).toEqual(SIZES[format])
  await test.info().attach(name, { body, contentType: "image/png" })
  if (evidenceDir) await writeFile(path.join(evidenceDir, name), body)
}

test("La placa del MVP del público, en historia y en post", async ({
  page,
  request,
}) => {
  const league = await createPublicMvpGame(request)
  await league.vote("Lucas Ferreyra")
  await league.vote("Lucas Ferreyra")
  await league.vote("Nicolás Barrera")
  await league.close()
  await page.goto(league.path)
  await expect(page.getByRole("button", { name: BUTTON })).toBeVisible(loading)
  await downloadPlaca(page, "Historia")
  await downloadPlaca(page, "Post")
  await page.keyboard.press("Escape")

  // El logro del ganador también tiene la placa del logro (E12.4), con sus votos (se ve
  // al desplegar todos los logros del partido, #263).
  const logros = page.getByRole("region", { name: "Logros del partido" })
  await logros.getByRole("button", { name: /^Ver los \d+ logros$/ }).click()
  await logros
    .getByRole("button", {
      name: "Compartir placa: MVP del público: Lucas Ferreyra, con 2 votos",
    })
    .click()
  const dialog = page.getByRole("dialog", {
    name: "Placa del logro de Lucas Ferreyra",
  })
  await dialog.getByRole("radio", { name: /Historia/ }).check()
  await expect(
    dialog.getByRole("img", { name: /formato historia/ }),
  ).toBeVisible({ timeout: 20_000 })
  const download = page.waitForEvent("download")
  await dialog.getByRole("button", { name: "Descargar placa" }).click()
  const body = await readFile(await (await download).path())
  expect(pngSize(body)).toEqual(SIZES.Historia)
  if (evidenceDir)
    await writeFile(
      path.join(evidenceDir, "logro-mvp-publico-historia.png"),
      body,
    )
})

test("Si gana un menor, no hay placa", async ({ page, request }) => {
  const league = await createPublicMvpGame(request)
  await league.vote("Juana Chiquita")
  await league.close()
  await page.goto(league.path)
  const section = page.getByRole("region", { name: "MVP del público" })
  await expect(section).toContainText("Juana C.", loading)
  await expect(section).toContainText("Ganador")
  await expect(page.getByRole("button", { name: BUTTON })).toHaveCount(0)
})
