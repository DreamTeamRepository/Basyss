import path from "node:path"
import { expect, test } from "@playwright/test"
import { createPublicMvpGame } from "./utils/publicMvp.ts"

// E12.6: en la página pública de un partido terminado con planilla, cualquiera (sin
// cuenta) vota el MVP del público una vez por celular; al volver a entrar ve que ya
// votó, y cuando cierra (se simula la hora) ve el ganador, los votos y el logro.

const evidenceDir = process.env.EVIDENCE_DIR

test.use({ storageState: { cookies: [], origins: [] } })
test.describe.configure({ timeout: 120_000 })
const loading = { timeout: 15_000 }

test("Votar el MVP del público, volver a entrar y ver el resultado al cerrar", async ({
  page,
  request,
}) => {
  const league = await createPublicMvpGame(request)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(league.path)
  const section = page.getByRole("region", { name: "MVP del público" })
  await expect(section).toBeVisible(loading)
  await expect(section).toContainText("Cierra mañana a las 12:00")
  const options = section.getByRole("radiogroup", {
    name: "Votá el MVP del público",
  })
  // Los cinco de mayor valoración, el primero el de más valoración, y "Otro".
  await expect(options.getByRole("radio")).toHaveCount(6)
  await expect(options.getByRole("radio").first()).toHaveAccessibleName(
    "Lucas Ferreyra (Maxikiosco Tato)",
  )
  await expect(section.getByRole("button", { name: "Votar" })).toBeDisabled()
  if (evidenceDir)
    await section.screenshot({
      path: path.join(evidenceDir, "mvp-publico-votar.png"),
    })

  // "Otro": cualquiera que jugó, aunque no esté entre los cinco (la menor, con la
  // inicial del apellido).
  await options.getByRole("radio", { name: "Otro" }).check()
  await section.getByRole("combobox", { name: "Otro jugador" }).click()
  await page.getByRole("option", { name: /Juana C\./ }).click()
  await section.getByRole("button", { name: "Votar" }).click()
  await expect(section.getByRole("status")).toHaveText(
    "Ya votaste a Juana C.. El resultado se ve cuando cierra.",
  )

  // Volver a entrar: el celular ya votó y no ve el formulario.
  await page.reload()
  await expect(section.getByRole("status")).toContainText(
    "Ya votaste a Juana C.",
    loading,
  )
  await expect(section.getByRole("button", { name: "Votar" })).toHaveCount(0)
  if (evidenceDir)
    await section.screenshot({
      path: path.join(evidenceDir, "mvp-publico-ya-voto.png"),
    })

  // Otros dos celulares votan a Lucas Ferreyra; el conteo sigue oculto.
  await league.vote("Lucas Ferreyra")
  await league.vote("Lucas Ferreyra")
  await page.reload()
  await expect(section.getByRole("status")).toBeVisible(loading)
  await expect(section).not.toContainText("votos")

  // Pasó el mediodía siguiente: el resultado.
  await league.close()
  await page.reload()
  await expect(section).toContainText("Votación cerrada", loading)
  await expect(section).toContainText("Ganador")
  await expect(section).toContainText("Lucas Ferreyra")
  await expect(section).toContainText("de 3 votos")
  const votes = section.getByRole("list", { name: "Votos del MVP del público" })
  await expect(votes.getByRole("listitem")).toHaveText([
    "Lucas Ferreyra2 votos",
    "Juana C. · tu voto1 voto",
  ])
  await expect(
    section.getByRole("button", {
      name: "Compartir placa del MVP del público",
    }),
  ).toBeVisible()
  // El ganador suma el logro, en el partido (después de los premios del partido y de la
  // fecha: se ve al desplegar todos, #263).
  const logros = page.getByRole("region", { name: "Logros del partido" })
  await logros.getByRole("button", { name: /^Ver los \d+ logros$/ }).click()
  await expect(
    logros.getByRole("link", {
      name: "MVP del público: Lucas Ferreyra, con 2 votos",
    }),
  ).toBeVisible()
  if (evidenceDir) {
    await section.screenshot({
      path: path.join(evidenceDir, "mvp-publico-resultado.png"),
    })
    await page.screenshot({
      path: path.join(evidenceDir, "mvp-publico-partido-celular.png"),
      fullPage: true,
    })
  }
})

test("Un partido de solo resultado no tiene votación", async ({
  page,
  request,
}) => {
  const league = await createPublicMvpGame(request, { detailed: false })
  // Sin votación la API responde null, no un 404: la página no deja errores en la
  // consola ni pedidos fallidos (pasaba en cada partido sin votación).
  const failed: string[] = []
  page.on("response", (r) => {
    if (r.status() >= 400) failed.push(`${r.status()} ${r.url()}`)
  })
  page.on("console", (m) => {
    if (m.type() === "error") failed.push(m.text())
  })
  await page.goto(league.path)
  await expect(page.getByRole("region", { name: "Resultado" })).toContainText(
    "Finalizado",
    loading,
  )
  await page.waitForLoadState("networkidle")
  await expect(
    page.getByRole("region", { name: "MVP del público" }),
  ).toHaveCount(0)
  expect(failed).toEqual([])
})
