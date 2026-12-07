import { readFile, writeFile } from "node:fs/promises"
import path from "node:path"
import {
  type APIRequestContext,
  expect,
  type Locator,
  type Page,
  test,
} from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

// E12.4: cada logro de un jugador mayor tiene su placa, que se genera (sin iniciar
// sesión) desde la sección "Logros" del jugador y desde la línea del logro en la página
// del partido, en historia y en post.

const apiUrl = `${process.env.VITE_API_URL}/api/v1`
// Si se define, las placas para revisar el diseño van ahí (nunca al repo).
const evidenceDir = process.env.EVIDENCE_DIR

test.use({ storageState: { cookies: [], origins: [] } })
// Cada prueba arma su liga por la API (cuatro partidos con planilla) y genera PNG grandes.
test.describe.configure({ timeout: 120_000 })
const loading = { timeout: 15_000 }

/** "2027-03-01T21:00:00": un día a partir de mañana (el plantel se carga hoy). */
const day = (offset: number) => {
  const date = new Date(Date.now() + (offset + 1) * 86_400_000)
  return `${date.toISOString().slice(0, 10)}T21:00:00`
}

/** El logo de un sponsor, dibujado en el navegador. */
async function drawLogo(page: Page) {
  const base64 = await page.evaluate(() => {
    const canvas = document.createElement("canvas")
    canvas.width = 256
    canvas.height = 256
    const c = canvas.getContext("2d")
    if (!c) throw new Error("Sin canvas")
    c.fillStyle = "#1D4ED8"
    c.beginPath()
    c.arc(128, 128, 120, 0, Math.PI * 2)
    c.fill()
    c.fillStyle = "#FFFFFF"
    c.font = "bold 110px sans-serif"
    c.textAlign = "center"
    c.fillText("LE", 128, 166)
    return canvas.toDataURL("image/png").split(",")[1]
  })
  return Buffer.from(base64, "base64")
}

/** Una liga por la API con cuatro partidos con planilla del jugador: el primero con su
 * primer doble-doble, el segundo con su primer triple-doble y el cuarto con su récord
 * personal de puntos (31, el anterior era 16). */
async function createLeague(
  page: Page,
  request: APIRequestContext,
  {
    sponsor,
    player,
    team,
  }: {
    sponsor: boolean
    player: { first_name: string; last_name: string }
    team: string
  },
) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const headers = {
    Authorization: `Bearer ${(await login.json()).access_token}`,
  }
  const send = async (url: string, data?: unknown, method = "post") => {
    const r = await request.fetch(`${apiUrl}${url}`, { method, headers, data })
    expect(r.ok(), await r.text()).toBeTruthy()
    return r.json()
  }
  const slug = `placa-logro-${Math.random().toString(36).substring(2, 10)}`
  await send("/organizations/", { name: "Liga de los logros", slug })
  const season = await send(`/orgs/${slug}/seasons`, { name: "2027" })
  const category = await send(`/orgs/${slug}/categories`, {
    name: "Primera",
    gender: "male",
  })
  const tournament = await send(`/orgs/${slug}/tournaments`, {
    name: "Liga Empresarial de Básquet de Villa María · Apertura 2027",
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  if (sponsor) {
    await send(`${t}/sponsor`, { name: "Lácteos del Pueblo" }, "put")
    const r = await request.put(`${apiUrl}${t}/sponsor/logo`, {
      headers,
      multipart: {
        file: {
          name: "logo.png",
          mimeType: "image/png",
          buffer: await drawLogo(page),
        },
      },
    })
    expect(r.ok(), await r.text()).toBeTruthy()
  }
  const teamIds = []
  for (const [name, short] of [
    [team, "MKT"],
    ["Tiro y Gimnasia", "TyG"],
    ["Balcap", "BAL"],
  ]) {
    teamIds.push(
      (await send(`/orgs/${slug}/teams`, { name, short_name: short })).id,
    )
  }
  const regs = (await send(`${t}/registrations`, { team_ids: teamIds }))
    .data as { id: string; team: { id: string } }[]
  const own = regs.find((r) => r.team.id === teamIds[0]) as { id: string }
  const roster: string[] = []
  for (let n = 1; n <= 5; n++) {
    const entry = await send(`${t}/registrations/${own.id}/roster/new-player`, {
      first_name: n === 1 ? player.first_name : "Jugador",
      last_name: n === 1 ? player.last_name : `MKT${n}`,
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
    [g.home.registration_id, g.away.registration_id].includes(own.id),
  )
  expect(games).toHaveLength(4)

  const lines = [
    { points: 12, rebounds: 10, assists: 0 },
    { points: 14, rebounds: 10, assists: 10 },
    { points: 16, rebounds: 2, assists: 0 },
    { points: 31, rebounds: 2, assists: 0 },
  ]
  for (const [index, game] of games.entries()) {
    const g = `${t}/games/${game.id}`
    await send(g, { scheduled_at: day(index * 7) }, "patch")
    await send(
      `${g}/lineups/${own.id}`,
      {
        players: roster.map((id) => ({ roster_entry_id: id, starter: true })),
      },
      "put",
    )
    await send(`${g}/status`, { status: "live" })
    const home = game.home.registration_id === own.id
    const points = lines[index].points
    await send(
      `${g}/result`,
      { home_score: home ? points : 10, away_score: home ? 10 : points },
      "put",
    )
    await send(`${g}/status`, { status: "final" })
    await send(
      `${g}/box-score/${own.id}`,
      {
        lines: [
          {
            roster_entry_id: roster[0],
            two_made: Math.floor(points / 2),
            two_attempted: Math.floor(points / 2),
            free_made: points % 2,
            free_attempted: points % 2,
            defensive_rebounds: lines[index].rebounds,
            assists: lines[index].assists,
          },
        ],
      },
      "put",
    )
  }
  return {
    base: `/${slug}/torneos/${tournament.id}`,
    games: games.map((g) => g.id),
  }
}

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

/** Abre la placa del logro con su botón, la descarga en los dos formatos y verifica el
 * nombre del archivo y las dimensiones de cada PNG. */
async function downloadBoth(
  page: Page,
  scope: Locator,
  button: string,
  name: string,
  files: { slug: string; evidence: string },
) {
  const dialog = page.getByRole("dialog", {
    name: `Placa del logro de ${name}`,
  })
  await scope.getByRole("button", { name: button, exact: true }).click()
  await expect(dialog).toBeVisible()
  for (const format of ["Historia", "Post"] as const) {
    await dialog.getByRole("radio", { name: new RegExp(format) }).check()
    // La vista previa, con su texto alternativo, aparece cuando la placa está lista.
    await expect(
      dialog.getByRole("img", {
        name: new RegExp(`formato ${format.toLowerCase()}`),
      }),
    ).toBeVisible({ timeout: 20_000 })
    const download = page.waitForEvent("download")
    await dialog.getByRole("button", { name: "Descargar placa" }).click()
    const file = await download
    expect(file.suggestedFilename()).toBe(
      `logro-${files.slug}-${format.toLowerCase()}.png`,
    )
    const body = await readFile(await file.path())
    expect(pngSize(body)).toEqual(SIZES[format])
    const evidence = `${files.evidence}-${format.toLowerCase()}.png`
    await test.info().attach(evidence, { body, contentType: "image/png" })
    if (evidenceDir) await writeFile(path.join(evidenceDir, evidence), body)
  }
  await page.keyboard.press("Escape")
  await expect(dialog).toBeHidden()
}

test("Placa del logro desde la sección Logros del jugador, con sponsor", async ({
  page,
  request,
}) => {
  const { base, games } = await createLeague(page, request, {
    sponsor: true,
    player: { first_name: "Lucas", last_name: "Ferreyra" },
    team: "Maxikiosco Tato",
  })
  await page.goto(`${base}/partidos/${games[3]}`)
  await page
    .getByRole("link", { name: "Récord personal de Lucas Ferreyra: 31 puntos" })
    .click()
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Lucas Ferreyra",
  )
  const cards = page.getByRole("region", { name: "Logros" })
  await expect(cards).toContainText("Récord personal de puntos", loading)
  if (evidenceDir)
    await page.screenshot({
      path: path.join(evidenceDir, "jugador-logros.png"),
      fullPage: true,
    })

  await downloadBoth(
    page,
    cards,
    "Compartir placa: Récord personal de Lucas Ferreyra: 31 puntos",
    "Lucas Ferreyra",
    {
      slug: "lucas-ferreyra-record-personal",
      evidence: "jugador-record",
    },
  )
  await downloadBoth(
    page,
    cards,
    "Compartir placa: Primer doble-doble de Lucas Ferreyra: 12 puntos y 10 rebotes",
    "Lucas Ferreyra",
    {
      slug: "lucas-ferreyra-primer-doble-doble",
      evidence: "jugador-doble-doble",
    },
  )
  await downloadBoth(
    page,
    cards,
    "Compartir placa: Primer triple-doble de Lucas Ferreyra: 14 puntos, 10 rebotes y 10 asistencias",
    "Lucas Ferreyra",
    {
      slug: "lucas-ferreyra-primer-triple-doble",
      evidence: "jugador-triple-doble",
    },
  )
})

test("Placa del logro desde la página del partido, sin sponsor y con nombres largos", async ({
  page,
  request,
}) => {
  const name = "Juan Martín Fernández Rodríguez"
  const { base, games } = await createLeague(page, request, {
    sponsor: false,
    player: { first_name: "Juan Martín", last_name: "Fernández Rodríguez" },
    team: "Club Social, Cultural y Deportivo Maxikiosco Tato de Villa María",
  })
  await page.goto(`${base}/partidos/${games[3]}`)
  const logros = page.getByRole("region", { name: "Logros del partido" })
  await expect(logros).toBeVisible(loading)
  if (evidenceDir)
    await page.screenshot({
      path: path.join(evidenceDir, "partido-logro.png"),
      fullPage: true,
    })
  await downloadBoth(
    page,
    logros,
    `Compartir placa: Récord personal de ${name}: 31 puntos`,
    name,
    {
      slug: "juan-martin-fernandez-rodriguez-record-personal",
      evidence: "partido-record",
    },
  )

  await page.goto(`${base}/partidos/${games[0]}`)
  const first = page.getByRole("region", { name: "Logros del partido" })
  await expect(first).toBeVisible(loading)
  await downloadBoth(
    page,
    first,
    `Compartir placa: Primer doble-doble de ${name}: 12 puntos y 10 rebotes`,
    name,
    {
      slug: "juan-martin-fernandez-rodriguez-primer-doble-doble",
      evidence: "partido-doble-doble",
    },
  )
})
