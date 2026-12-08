import { readFile, writeFile } from "node:fs/promises"
import path from "node:path"
import { expect, type Locator, type Page, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`
const evidenceDir = process.env.EVIDENCE_DIR

test.use({ storageState: { cookies: [], origins: [] } })
// Arma su liga por la API: ocho partidos con planilla.
test.setTimeout(180_000)

/** "2027-03-01T21:00:00": un día a partir de mañana (el plantel se carga hoy). */
const day = (offset: number) => {
  const date = new Date(Date.now() + (offset + 1) * 86_400_000)
  return `${date.toISOString().slice(0, 10)}T21:00:00`
}

/** El ancho y el alto de un PNG, leídos de su cabecera (IHDR). */
function pngSize(buffer: Buffer) {
  expect(buffer.subarray(1, 4).toString("ascii")).toBe("PNG")
  return { width: buffer.readUInt32BE(16), height: buffer.readUInt32BE(20) }
}

const SIZES = {
  Historia: { width: 1080, height: 1920 },
  Post: { width: 1080, height: 1350 },
} as const

/** Abre la placa del logro (E12.4), verifica su texto alternativo y descarga los dos
 * formatos. */
async function downloadPlaca(
  page: Page,
  scope: Locator,
  button: string,
  alt: string,
  files: { slug: string; evidence: string },
) {
  const dialog = page.getByRole("dialog", {
    name: "Placa del logro de Martín Goyeneche",
  })
  await scope.getByRole("button", { name: button, exact: true }).click()
  await expect(dialog).toBeVisible()
  for (const format of ["Historia", "Post"] as const) {
    await dialog.getByRole("radio", { name: new RegExp(format) }).check()
    const image = dialog.getByRole("img", {
      name: new RegExp(`formato ${format.toLowerCase()}`),
    })
    await expect(image).toBeVisible({ timeout: 20_000 })
    await expect(image).toHaveAccessibleName(new RegExp(alt))
    const download = page.waitForEvent("download")
    await dialog.getByRole("button", { name: "Descargar placa" }).click()
    const file = await download
    expect(file.suggestedFilename()).toBe(
      `logro-${files.slug}-${format.toLowerCase()}.png`,
    )
    const body = await readFile(await file.path())
    expect(pngSize(body)).toEqual(SIZES[format])
    const evidence = `${files.evidence}-${format.toLowerCase()}.png`
    if (evidenceDir) await writeFile(path.join(evidenceDir, evidence), body)
  }
  await page.keyboard.press("Escape")
  await expect(dialog).toBeHidden()
}

test("El hito de puntos y las rachas aparecen en el partido y en el jugador (E12.2)", async ({
  page,
  request,
}) => {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const headers = {
    Authorization: `Bearer ${(await login.json()).access_token}`,
  }
  const send = async (path: string, data?: unknown, method = "post") => {
    const r = await request.fetch(`${apiUrl}${path}`, { method, headers, data })
    expect(r.ok(), await r.text()).toBeTruthy()
    return r.json()
  }
  const slug = `rachas-${Math.random().toString(36).substring(2, 10)}`
  await send("/organizations/", { name: "Liga de rachas", slug })
  const season = await send(`/orgs/${slug}/seasons`, { name: "2027" })
  const category = await send(`/orgs/${slug}/categories`, {
    name: "Primera",
    gender: "male",
  })
  const tournament = await send(`/orgs/${slug}/tournaments`, {
    name: "Apertura 2027",
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  const teamIds = []
  for (const [name, short] of [
    ["Maxikiosco Tato", "MKT"],
    ["Tiro y Gimnasia", "TyG"],
    ["Balcap", "BAL"],
    ["Unión Central", "UNC"],
    ["Sportivo Norte", "SPN"],
  ]) {
    teamIds.push(
      (await send(`/orgs/${slug}/teams`, { name, short_name: short })).id,
    )
  }
  const regs = (await send(`${t}/registrations`, { team_ids: teamIds }))
    .data as { id: string; team: { id: string } }[]
  const mkt = regs.find((r) => r.team.id === teamIds[0]) as { id: string }
  const roster: string[] = []
  for (let n = 1; n <= 5; n++) {
    const entry = await send(`${t}/registrations/${mkt.id}/roster/new-player`, {
      first_name: n === 1 ? "Martín" : "Jugador",
      last_name: n === 1 ? "Goyeneche" : `MKT${n}`,
      birth_date: "1995-01-01",
      document_type: "dni",
      document_number: String(
        Math.floor(10_000_000 + Math.random() * 89_999_999),
      ),
      jersey_number: n,
    })
    roster.push(entry.id)
  }
  const stage = await send(`${t}/stages`, { name: "Fase regular" })
  const group = await send(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    legs: 2,
    slots: { registration_ids: regs.map((r) => r.id) },
  })
  await send(`${t}/groups/${group.id}/fixture/round-robin`)
  const games = (
    (await send(`${t}/games`, undefined, "get")).data as {
      id: string
      home: { registration_id: string | null }
      away: { registration_id: string | null }
    }[]
  ).filter((g) =>
    [g.home.registration_id, g.away.registration_id].includes(mkt.id),
  )
  expect(games).toHaveLength(8)

  // Los puntos de Martín Goyeneche, en el orden de las fechas: una racha de cuatro
  // (la mejor), un partido de 4 que la corta y otra de tres que sigue vigente. En el
  // último llega a 103 puntos: el hito de 100.
  const points = [12, 14, 16, 18, 4, 11, 13, 15]
  for (const [index, game] of games.entries()) {
    const g = `${t}/games/${game.id}`
    await send(g, { scheduled_at: day(index * 7) }, "patch")
    await send(
      `${g}/lineups/${mkt.id}`,
      {
        players: roster.map((id) => ({ roster_entry_id: id, starter: true })),
      },
      "put",
    )
    await send(`${g}/status`, { status: "live" })
    const home = game.home.registration_id === mkt.id
    const own = points[index]
    await send(
      `${g}/result`,
      { home_score: home ? own : 10, away_score: home ? 10 : own },
      "put",
    )
    await send(`${g}/status`, { status: "final" })
    await send(
      `${g}/box-score/${mkt.id}`,
      {
        lines: [
          {
            roster_entry_id: roster[0],
            two_made: Math.floor(own / 2),
            two_attempted: Math.floor(own / 2),
            free_made: own % 2,
            free_attempted: own % 2,
          },
        ],
      },
      "put",
    )
  }
  const gamePage = (index: number) =>
    `/${slug}/torneos/${tournament.id}/partidos/${games[index].id}`

  // El último partido: el hito y la racha vigente.
  await page.goto(gamePage(7))
  const logros = page.getByRole("region", { name: "Logros del partido" })
  await expect(
    logros.getByRole("link", {
      name: "Martín Goyeneche llegó a 100 puntos en Basyss",
    }),
  ).toBeVisible()
  await expect(
    logros.getByRole("link", {
      name: "Racha de Martín Goyeneche: 3 partidos seguidos con 10 puntos o más",
    }),
  ).toBeVisible()
  if (evidenceDir)
    await page.screenshot({
      path: path.join(evidenceDir, "partido-hito-racha.png"),
      fullPage: true,
    })
  // Las placas del hito y de la racha, con sus textos.
  await downloadPlaca(
    page,
    logros,
    "Compartir placa: Martín Goyeneche llegó a 100 puntos en Basyss",
    "103 en total · 15 en el partido",
    { slug: "martin-goyeneche-hito-de-carrera", evidence: "placa-hito" },
  )
  await downloadPlaca(
    page,
    logros,
    "Compartir placa: Racha de Martín Goyeneche: 3 partidos seguidos con 10 puntos o más",
    "Sigue vigente",
    { slug: "martin-goyeneche-racha", evidence: "placa-racha" },
  )

  // El cuarto: la racha llega a cuatro. El quinto la corta: ni racha ni hito (puede
  // tener los premios de E12.3, como el MVP del partido).
  await page.goto(gamePage(3))
  await expect(
    page
      .getByRole("region", { name: "Logros del partido" })
      .getByText(
        "Racha de Martín Goyeneche: 4 partidos seguidos con 10 puntos o más",
      ),
  ).toBeVisible()
  await page.goto(gamePage(4))
  await expect(page.getByRole("region", { name: "Resultado" })).toBeVisible()
  await expect(
    page.getByText(/^Racha de |llegó a [\d.]+ puntos en Basyss/),
  ).toHaveCount(0)

  // El jugador: el hito, la racha vigente y la mejor (las intermedias no se muestran).
  await page.goto(gamePage(7))
  await page
    .getByRole("link", {
      name: "Martín Goyeneche llegó a 100 puntos en Basyss",
    })
    .click()
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Martín Goyeneche",
  )
  const cards = page.getByRole("region", { name: "Logros" })
  await expect(cards).toContainText("100 puntos en Basyss")
  await expect(cards).toContainText("103 en total · 15 en el partido")
  await expect(cards).toContainText("Racha vigente")
  await expect(cards).toContainText("3 partidos seguidos con 10 puntos o más")
  await expect(cards).toContainText("Mejor racha")
  await expect(cards).toContainText("4 partidos seguidos con 10 puntos o más")
  await expect(cards.getByRole("link", { name: /racha/i })).toHaveCount(2)
  if (evidenceDir) {
    await page.screenshot({
      path: path.join(evidenceDir, "jugador-hito-rachas.png"),
      fullPage: true,
    })
    await page.setViewportSize({ width: 390, height: 844 })
    await page.screenshot({
      path: path.join(evidenceDir, "jugador-hito-rachas-celular.png"),
      fullPage: true,
    })
    await page.setViewportSize({ width: 1280, height: 720 })
  }
  await cards.getByRole("link", { name: /Mejor racha/ }).click()
  await expect(page).toHaveURL(new RegExp(`/partidos/${games[3].id}$`))
})
