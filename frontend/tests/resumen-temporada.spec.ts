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

// E12.7: cuando termina el torneo, el jugador mayor tiene su resumen de temporada en la
// página pública del jugador: una serie de placas que se recorre y se descarga, cada una
// en historia y en post. Compara con su torneo anterior, aunque sea de otra
// organización.

const apiUrl = `${process.env.VITE_API_URL}/api/v1`
// Si se define, las placas para revisar el diseño van ahí (nunca al repo).
const evidenceDir = process.env.EVIDENCE_DIR

test.use({ storageState: { cookies: [], origins: [] } })
// Arma dos ligas por la API y genera diez PNG grandes.
test.describe.configure({ timeout: 180_000 })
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
    c.fillStyle = "#15803D"
    c.beginPath()
    c.arc(128, 128, 120, 0, Math.PI * 2)
    c.fill()
    c.fillStyle = "#FFFFFF"
    c.font = "bold 110px sans-serif"
    c.textAlign = "center"
    c.fillText("LP", 128, 166)
    return canvas.toDataURL("image/png").split(",")[1]
  })
  return Buffer.from(base64, "base64")
}

interface Line {
  points: number
  threes?: number
  /** Los triples tirados (si no, el doble de los convertidos). */
  threesAttempted?: number
  rebounds?: number
  assists?: number
}

interface Player {
  first_name: string
  last_name: string
  document_number: string
}

/** Una liga por la API con un torneo de tres equipos (tres partidos, dos del equipo del
 * jugador, con su planilla). El partido de los otros dos se termina solo con
 * `finishRest`. */
async function createLeague(
  page: Page,
  request: APIRequestContext,
  {
    name,
    tournamentName,
    team,
    player,
    lines,
    firstDay,
    sponsor = false,
  }: {
    name: string
    tournamentName: string
    team: string
    player: Player
    lines: Line[]
    firstDay: number
    sponsor?: boolean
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
  const slug = `resumen-${Math.random().toString(36).substring(2, 10)}`
  await send("/organizations/", { name, slug })
  const season = await send(`/orgs/${slug}/seasons`, { name: "2027" })
  const category = await send(`/orgs/${slug}/categories`, {
    name: "Primera",
    gender: "male",
  })
  const tournament = await send(`/orgs/${slug}/tournaments`, {
    name: tournamentName,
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
  for (const [teamName, short] of [
    [team, "TYG"],
    ["Río Uruguay Seguros", "RUS"],
    ["Balcap", "BAL"],
  ]) {
    const created = await send(`/orgs/${slug}/teams`, {
      name: teamName,
      short_name: short,
    })
    teamIds.push(created.id)
  }
  // El color del equipo del jugador, para el fondo de las placas.
  await send(
    `/orgs/${slug}/teams/${teamIds[0]}/brand`,
    { primary_color: "#15803D", secondary_color: "#FACC15" },
    "patch",
  )
  const regs = (await send(`${t}/registrations`, { team_ids: teamIds }))
    .data as { id: string; team: { id: string } }[]
  const own = regs.find((r) => r.team.id === teamIds[0]) as { id: string }
  const roster: string[] = []
  let personId = ""
  for (let n = 1; n <= 5; n++) {
    const entry = await send(`${t}/registrations/${own.id}/roster/new-player`, {
      first_name: n === 1 ? player.first_name : "Jugador",
      last_name: n === 1 ? player.last_name : `TYG${n}`,
      birth_date: "1995-01-01",
      document_type: "dni",
      document_number:
        n === 1
          ? player.document_number
          : String(Math.floor(10_000_000 + Math.random() * 89_999_999)),
      jersey_number: n,
    })
    roster.push(entry.id)
    if (n === 1) personId = entry.person_id
  }
  const stage = await send(`${t}/stages`, { name: "Fase regular" })
  const group = await send(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: regs.map((r) => r.id) },
  })
  await send(`${t}/groups/${group.id}/fixture/round-robin`)
  const all = (await send(`${t}/games`, undefined, "get")).data as {
    id: string
    home: { registration_id: string | null }
    away: { registration_id: string | null }
  }[]
  const games = all.filter((g) =>
    [g.home.registration_id, g.away.registration_id].includes(own.id),
  )
  expect(games).toHaveLength(lines.length)
  for (const [index, game] of games.entries()) {
    const g = `${t}/games/${game.id}`
    const line = lines[index]
    await send(g, { scheduled_at: day(firstDay + index * 7) }, "patch")
    await send(
      `${g}/lineups/${own.id}`,
      {
        players: roster.map((id) => ({ roster_entry_id: id, starter: true })),
      },
      "put",
    )
    await send(`${g}/status`, { status: "live" })
    const home = game.home.registration_id === own.id
    await send(
      `${g}/result`,
      { home_score: home ? 78 : 71, away_score: home ? 71 : 78 },
      "put",
    )
    await send(`${g}/status`, { status: "final" })
    const threes = line.threes ?? 0
    const twos = line.points - 3 * threes
    await send(
      `${g}/box-score/${own.id}`,
      {
        lines: [
          {
            roster_entry_id: roster[0],
            two_made: Math.floor(twos / 2),
            two_attempted: Math.floor(twos / 2) + 2,
            free_made: twos % 2,
            free_attempted: twos % 2,
            three_made: threes,
            three_attempted: line.threesAttempted ?? threes * 2,
            defensive_rebounds: line.rebounds ?? 0,
            assists: line.assists ?? 0,
          },
        ],
      },
      "put",
    )
  }
  const finishRest = async () => {
    for (const game of all.filter((g) => !games.includes(g))) {
      // Cargar el resultado de un partido programado lo finaliza.
      await send(
        `${t}/games/${game.id}/result`,
        { home_score: 64, away_score: 59 },
        "put",
      )
    }
  }
  return { base: `/${slug}/torneos/${tournament.id}`, finishRest, personId }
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

/** Abre la placa con su botón, la descarga en los dos formatos y verifica el nombre del
 * archivo y las dimensiones de cada PNG. */
async function downloadBoth(
  page: Page,
  summary: Locator,
  title: string,
  name: string,
  files: { slug: string; evidence: string },
) {
  await summary
    .getByRole("button", { name: `Compartir placa: ${title}` })
    .click()
  const dialog = page.getByRole("dialog", { name: `${title} · ${name}` })
  await expect(dialog).toBeVisible()
  for (const format of ["Historia", "Post"] as const) {
    await dialog.getByRole("radio", { name: new RegExp(format) }).check()
    await expect(
      dialog.getByRole("img", {
        name: new RegExp(`formato ${format.toLowerCase()}`),
      }),
    ).toBeVisible({ timeout: 20_000 })
    const download = page.waitForEvent("download")
    await dialog.getByRole("button", { name: "Descargar placa" }).click()
    const saved = await download
    expect(saved.suggestedFilename()).toBe(
      `${files.slug}-${format.toLowerCase()}.png`,
    )
    const body = await readFile(await saved.path())
    expect(pngSize(body)).toEqual(SIZES[format])
    const evidence = `${files.evidence}-${format.toLowerCase()}.png`
    await test.info().attach(evidence, { body, contentType: "image/png" })
    if (evidenceDir) await writeFile(path.join(evidenceDir, evidence), body)
  }
  await page.keyboard.press("Escape")
  await expect(dialog).toBeHidden()
}

/** Las placas del resumen, en orden: el título y el nombre del archivo. */
const SLIDES = [
  ["Tu temporada", "portada"],
  ["Tu lugar en los líderes", "lideres"],
  ["Tu mejor partido", "mejor-partido"],
  ["Contra tu torneo anterior", "torneo-anterior"],
  ["Tus logros del torneo", "logros"],
] as const

test("Resumen de temporada: se recorre y cada placa se descarga en los dos formatos", async ({
  page,
  request,
}) => {
  const player = {
    first_name: "Nicolás",
    last_name: "Barrera",
    document_number: String(
      Math.floor(10_000_000 + Math.random() * 89_999_999),
    ),
  }
  // Su torneo anterior, en otra organización.
  await createLeague(page, request, {
    name: "Liga del Centro",
    tournamentName: "Apertura 2027",
    team: "Tiro y Gimnasia",
    player,
    // 3 de 7 en triples (43%) y 56 puntos.
    lines: [
      { points: 30, threes: 2, threesAttempted: 4 },
      { points: 26, threes: 1, threesAttempted: 3 },
    ],
    firstDay: 0,
  })
  const { base, finishRest, personId } = await createLeague(page, request, {
    name: "Liga Empresarial de Básquet",
    tournamentName: "Clausura 2027",
    team: "Tiro y Gimnasia",
    player,
    // 4 de 7 en triples (57%). El primero, su primer doble-doble; el segundo, los 100
    // puntos en Basyss y su récord personal de puntos. Con los premios y la racha son
    // siete tipos de logro: la placa muestra los cinco más importantes (#263).
    lines: [
      { points: 29, threes: 3, threesAttempted: 4, rebounds: 11, assists: 4 },
      { points: 31, threes: 1, threesAttempted: 3, rebounds: 6, assists: 3 },
    ],
    firstDay: 30,
    sponsor: true,
  })

  // Con el torneo sin terminar, no hay resumen.
  const players = page.waitForResponse(/season-summary/)
  await page.goto(`${base}/jugadores/${personId}`)
  await players
  await expect(
    page.getByRole("heading", { level: 1, name: "Nicolás Barrera" }),
  ).toBeVisible(loading)
  await expect(
    page.getByRole("heading", { name: "Resumen de temporada" }),
  ).toHaveCount(0)

  // Se termina el último partido: aparece el resumen.
  await finishRest()
  await page.reload()
  const summary = page.getByRole("region", { name: "Resumen de temporada" })
  await expect(summary).toBeVisible(loading)
  await expect(summary).toContainText("5 placas")
  if (evidenceDir)
    await page.screenshot({
      path: path.join(evidenceDir, "jugador-resumen.png"),
      fullPage: true,
    })

  const previous = summary.getByRole("button", { name: "Placa anterior" })
  const next = summary.getByRole("button", { name: "Placa siguiente" })
  await expect(previous).toBeDisabled()
  for (const [index, [title, file]] of SLIDES.entries()) {
    await expect(summary).toContainText(`Placa ${index + 1} de 5`)
    await expect(summary).toContainText(title)
    await expect(
      summary.getByRole("img", { name: new RegExp(`"${title}"`) }),
    ).toBeVisible()
    await downloadBoth(page, summary, title, "Nicolás Barrera", {
      slug: `temporada-nicolas-barrera-${file}`,
      evidence: `temporada-${file}`,
    })
    if (index < SLIDES.length - 1) await next.click()
  }
  await expect(next).toBeDisabled()
  // Los logros, del más importante al menos y uno por tipo: el hito y el primer
  // doble-doble entran; el equipo ideal y el récord personal quedan afuera (#263).
  const logros = summary.getByRole("img", {
    name: /"Tus logros del torneo"/,
  })
  await expect(logros).toHaveAccessibleName(
    new RegExp(
      [
        "100 puntos en Basyss: 116 en total · 31 en el partido",
        "MVP de la fecha: 2 veces",
        "Primer doble-doble: 29 puntos y 11 rebotes",
        "MVP del partido: 2 veces",
        "Racha: 4 partidos seguidos con 10 puntos o más",
      ].join(", "),
    ),
  )
  await expect(logros).not.toHaveAccessibleName(/Equipo ideal|Récord/)
  // Compara con el torneo de la otra organización; la diferencia de triples, en
  // porcentaje.
  await previous.click()
  await expect(summary).toContainText("Contra tu torneo anterior")
  const anterior = summary.getByRole("img", { name: /Contra Apertura 2027/ })
  await expect(anterior).toBeVisible()
  await expect(anterior).toHaveAccessibleName(
    /en triples 57% \(antes 43%, \+14%\)/,
  )
})

test("Resumen de temporada con nombres largos, sin sponsor y sin torneo anterior", async ({
  page,
  request,
}) => {
  const name = "Juan Martín Fernández Rodríguez"
  const { base, finishRest, personId } = await createLeague(page, request, {
    name: "Asociación Regional de Básquet",
    tournamentName:
      "Liga Empresarial de Básquet de Villa María · Torneo Clausura 2027",
    team: "Club Social, Cultural y Deportivo Maxikiosco Tato de Villa María",
    player: {
      first_name: "Juan Martín",
      last_name: "Fernández Rodríguez",
      document_number: String(
        Math.floor(10_000_000 + Math.random() * 89_999_999),
      ),
    },
    lines: [{ points: 8 }, { points: 6, rebounds: 4 }],
    firstDay: 60,
  })
  await finishRest()
  await page.goto(`${base}/jugadores/${personId}`)
  const summary = page.getByRole("region", { name: "Resumen de temporada" })
  await expect(summary).toBeVisible(loading)
  // Sin torneo anterior no hay comparación: portada, líderes, mejor partido y logros
  // (fue el MVP de sus partidos).
  await expect(summary).toContainText("4 placas")
  const next = summary.getByRole("button", { name: "Placa siguiente" })
  for (const [index, [title, file]] of [
    ["Tu temporada", "portada"],
    ["Tu lugar en los líderes", "lideres"],
    ["Tu mejor partido", "mejor-partido"],
    ["Tus logros del torneo", "logros"],
  ].entries()) {
    await expect(summary).toContainText(`Placa ${index + 1} de 4`)
    await downloadBoth(page, summary, title, name, {
      slug: `temporada-juan-martin-fernandez-rodriguez-${file}`,
      evidence: `largo-${file}`,
    })
    if (index < 3) await next.click()
  }
})
