import { readFile, writeFile } from "node:fs/promises"
import path from "node:path"
import {
  type APIRequestContext,
  expect,
  type Page,
  test,
} from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

// E11.6: desde la planilla pública de un partido terminado y desde la página del
// jugador, cualquiera (sin iniciar sesión) genera la placa de la línea de un jugador
// mayor en historia y en post. Nunca de un menor, y solo de partidos con planilla.

const apiUrl = `${process.env.VITE_API_URL}/api/v1`
// Si se define, las placas para revisar el diseño van ahí (nunca al repo).
const evidenceDir = process.env.EVIDENCE_DIR

test.use({ storageState: { cookies: [], origins: [] } })
// Cada prueba arma su liga por la API (planteles, planillas) y genera PNG grandes.
test.describe.configure({ timeout: 120_000 })
// La primera lectura de una página puede tardar con varias pruebas en paralelo.
const loading = { timeout: 15_000 }

type Game = {
  id: string
  home: { label: string; registration_id: string }
  away: { label: string; registration_id: string }
}

type Line = {
  two: number
  three?: [number, number]
  free?: number
  reb?: number
  ast?: number
  stl?: number
  blk?: number
}

/** Una línea de planilla que suma `points` en dobles y libres. */
const plain = (points: number): Line => ({
  two: Math.floor(points / 2),
  free: points % 2,
  reb: 3,
  ast: 1,
})

/** Una liga por la API, con sponsor: Maxikiosco Tato (con colores) juega con planilla
 * contra Tiro Federal y contra Río Uruguay Seguros; en su plantel están Lucas Ferreyra
 * (23) y una menor, Juana Chiquita. Río Uruguay Seguros y Balcap, de solo resultado. */
async function createLeague(request: APIRequestContext) {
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
  const slug = `linea-${Math.random().toString(36).substring(2, 10)}`
  await send("/organizations/", { name: "Liga de las líneas", slug })
  const season = await send(`/orgs/${slug}/seasons`, { name: "2026" })
  const category = await send(`/orgs/${slug}/categories`, {
    name: "Primera",
    gender: "male",
  })
  const tournament = await send(`/orgs/${slug}/tournaments`, {
    name: "Liga Empresarial · Clausura 2026",
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  await send(`${t}/sponsor`, { name: "Lácteos del Pueblo" }, "put")
  const teams: Record<string, string> = {}
  for (const [name, short] of [
    ["Maxikiosco Tato", "MKT"],
    ["Tiro Federal y Gimnasia", "CASTF"],
    ["Río Uruguay Seguros", "RUS"],
    ["Balcap", "BAL"],
  ]) {
    teams[short] = (
      await send(`/orgs/${slug}/teams`, { name, short_name: short })
    ).id
  }
  await send(
    `/orgs/${slug}/teams/${teams.MKT}/brand`,
    { primary_color: "#C8102E", secondary_color: "#FACC15" },
    "patch",
  )
  // Un amarillo: la placa lo oscurece para que el blanco se lea.
  await send(
    `/orgs/${slug}/teams/${teams.CASTF}/brand`,
    { primary_color: "#FACC15", secondary_color: "#1D4ED8" },
    "patch",
  )
  const regs = (
    await send(`${t}/registrations`, { team_ids: Object.values(teams) })
  ).data as { id: string; team: { id: string } }[]
  const reg = (short: string) =>
    regs.find((r) => r.team.id === teams[short])?.id as string
  const stage = await send(`${t}/stages`, { name: "Fase regular" })
  const group = await send(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: regs.map((r) => r.id) },
  })
  await send(`${t}/groups/${group.id}/fixture/round-robin`)
  const games = (await send(`${t}/games`, undefined, "get")).data as Game[]
  const between = (a: string, b: string) => {
    const game = games.find((g) =>
      [g.home.registration_id, g.away.registration_id].every((id) =>
        [reg(a), reg(b)].includes(id),
      ),
    )
    if (!game) throw new Error(`No hay partido entre ${a} y ${b}`)
    return game
  }

  // Los planteles: cinco mayores por equipo; en Maxikiosco Tato, Lucas Ferreyra (23)
  // primero y una menor al final.
  const roster: Record<string, { id: string; person_id: string }[]> = {}
  for (const short of ["MKT", "CASTF", "RUS"]) {
    const id = reg(short)
    roster[id] = []
    const people: Array<[string, string, string, number]> = [
      ...[1, 2, 3, 4, 5].map(
        (n) =>
          [
            short === "MKT" && n === 1
              ? "Lucas"
              : short === "CASTF" && n === 1
                ? "Maximiliano"
                : "Jugador",
            short === "MKT" && n === 1
              ? "Ferreyra"
              : // Un apellido compuesto que no entra en la banda.
                short === "CASTF" && n === 1
                ? "Fernández de la Cruz Rodríguez"
                : `${short}N${n}`,
            "1995-01-01",
            short === "MKT" && n === 1 ? 23 : n + 10,
          ] as [string, string, string, number],
      ),
      ...(short === "MKT"
        ? ([["Juana", "Chiquita", "2013-03-01", 8]] as Array<
            [string, string, string, number]
          >)
        : []),
    ]
    for (const [first, last, birth, jersey] of people) {
      roster[id].push(
        await send(`${t}/registrations/${id}/roster/new-player`, {
          first_name: first,
          last_name: last,
          birth_date: birth,
          document_type: "dni",
          document_number: String(
            Math.floor(10_000_000 + Math.random() * 89_999_999),
          ),
          jersey_number: jersey,
        }),
      )
    }
  }

  /** Un partido con planilla: alineaciones, en juego, resultado (la suma de las
   * líneas), planillas y finalizado. */
  const play = async (game: Game, lines: Record<string, Line[]>) => {
    const g = `${t}/games/${game.id}`
    const points = (ls: Line[]) =>
      ls.reduce(
        (sum, l) => sum + 2 * l.two + 3 * (l.three?.[0] ?? 0) + (l.free ?? 0),
        0,
      )
    for (const side of [game.home, game.away]) {
      const id = side.registration_id
      await send(
        `${g}/lineups/${id}`,
        {
          players: roster[id].map((entry, n) => ({
            roster_entry_id: entry.id,
            starter: n < 5,
          })),
        },
        "put",
      )
    }
    await send(`${g}/status`, { status: "live" })
    await send(
      `${g}/result`,
      {
        home_score: points(lines[game.home.registration_id]),
        away_score: points(lines[game.away.registration_id]),
      },
      "put",
    )
    for (const side of [game.home, game.away]) {
      const id = side.registration_id
      await send(
        `${g}/box-score/${id}`,
        {
          lines: lines[id].map((l, n) => ({
            roster_entry_id: roster[id][n].id,
            two_made: l.two,
            two_attempted: l.two + 3,
            three_made: l.three?.[0] ?? 0,
            three_attempted: l.three?.[1] ?? 0,
            free_made: l.free ?? 0,
            free_attempted: l.free ?? 0,
            defensive_rebounds: l.reb ?? 0,
            assists: l.ast ?? 0,
            steals: l.stl ?? 0,
            blocks: l.blk ?? 0,
          })),
        },
        "put",
      )
    }
    await send(`${g}/status`, { status: "final" })
  }

  // Contra Tiro Federal: 31 puntos, 12 rebotes, 5 asistencias y 3-7 en triples (más
  // que sus 2 robos y su tapa: va el triple).
  const castf = between("MKT", "CASTF")
  await play(castf, {
    [reg("MKT")]: [
      { two: 11, three: [3, 7], reb: 12, ast: 5, stl: 2, blk: 1 },
      plain(13),
      plain(12),
      plain(10),
      plain(8),
      plain(4),
    ],
    [reg("CASTF")]: [20, 16, 12, 10, 10].map(plain),
  })
  // Contra Río Uruguay Seguros: 0-2 en triples y 6 robos (va el robo).
  const rus = between("MKT", "RUS")
  await play(rus, {
    [reg("MKT")]: [
      { two: 9, three: [0, 2], reb: 7, ast: 9, stl: 6, blk: 2 },
      plain(10),
      plain(10),
      plain(8),
      plain(6),
      plain(2),
    ],
    [reg("RUS")]: [20, 10, 10, 6, 4].map(plain),
  })
  // De solo resultado, sin planilla.
  const resultOnly = between("RUS", "BAL")
  await send(
    `${t}/games/${resultOnly.id}/result`,
    { home_score: 61, away_score: 60 },
    "put",
  )

  const base = `/${slug}/torneos/${tournament.id}`
  const mkt = roster[reg("MKT")]
  return {
    castf: `${base}/partidos/${castf.id}`,
    resultOnly: `${base}/partidos/${resultOnly.id}`,
    lucas: `${base}/jugadores/${mkt[0].person_id}`,
    minor: `${base}/jugadores/${mkt[mkt.length - 1].person_id}`,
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

const LUCAS = { name: "Lucas Ferreyra", file: "lucas-ferreyra" }
const BUTTON = `Compartir placa de ${LUCAS.name}`

/** Abre el diálogo de la placa de un jugador (Lucas, si no se dice otro), elige el formato, comprueba los números (en el
 * texto alternativo) y descarga el PNG. */
async function downloadPlaca(
  page: Page,
  format: keyof typeof SIZES,
  stats: RegExp,
  name: string,
  who = LUCAS,
) {
  const dialog = page.getByRole("dialog", { name: `Placa de ${who.name}` })
  if (!(await dialog.isVisible())) {
    await page
      .getByRole("button", { name: `Compartir placa de ${who.name}` })
      .click()
  }
  await expect(dialog).toBeVisible()
  await dialog.getByRole("radio", { name: new RegExp(format) }).check()
  // La vista previa, con su texto alternativo, aparece cuando la placa está lista.
  const preview = dialog.getByRole("img", {
    name: new RegExp(`formato ${format.toLowerCase()}`),
  })
  await expect(preview).toBeVisible({ timeout: 20_000 })
  await expect(preview).toHaveAccessibleName(stats)
  const download = page.waitForEvent("download")
  await dialog.getByRole("button", { name: "Descargar placa" }).click()
  const file = await download
  expect(file.suggestedFilename()).toBe(
    `linea-${who.file}-${format.toLowerCase()}.png`,
  )
  const body = await readFile(await file.path())
  expect(pngSize(body)).toEqual(SIZES[format])
  await test.info().attach(name, { body, contentType: "image/png" })
  if (evidenceDir) await writeFile(path.join(evidenceDir, name), body)
}

/** Una captura de la página, para revisar el diseño. */
async function shot(page: Page, name: string) {
  const body = await page.screenshot({ fullPage: true })
  await test.info().attach(name, { body, contentType: "image/png" })
  if (evidenceDir) await writeFile(path.join(evidenceDir, name), body)
}

const CASTF_STATS = /31 puntos, 12 rebotes, 5 asistencias, 3-7 triples$/
const RUS_STATS = /18 puntos, 7 rebotes, 9 asistencias, 6 robos$/

test("Placa de la línea desde la planilla del partido, en historia y post", async ({
  page,
  request,
}) => {
  const { castf } = await createLeague(request)
  await page.goto(castf)
  const planilla = page.getByRole("region", {
    name: "Planilla de Maxikiosco Tato",
  })
  await expect(planilla).toBeVisible(loading)
  await downloadPlaca(
    page,
    "Historia",
    CASTF_STATS,
    "linea-planilla-historia.png",
  )
  await expect(
    page.getByRole("dialog").getByRole("img", { name: /vs\. Tiro Federal/ }),
  ).toBeVisible()
  await downloadPlaca(page, "Post", CASTF_STATS, "linea-planilla-post.png")
  await page.keyboard.press("Escape")
  await shot(page, "planilla-botones.png")
  // Del rival (amarillo, con un apellido largo y sin triples: va el robo o la tapa).
  await downloadPlaca(
    page,
    "Historia",
    /20 puntos, 3 rebotes, 1 asistencias, 0 robos$/,
    "linea-rival-historia.png",
    {
      name: "Maximiliano Fernández de la Cruz Rodríguez",
      file: "maximiliano-fernandez-de-la-cruz-rodriguez",
    },
  )
  await page.keyboard.press("Escape")
  // La menor está en la planilla, con nombre e inicial, pero sin placa.
  await expect(planilla.getByRole("link", { name: "Juana C." })).toBeVisible()
  await expect(
    page.getByRole("button", { name: /Compartir placa de Juana/ }),
  ).toHaveCount(0)
  // Los mayores de los dos equipos sí: cinco por lado.
  await expect(
    page.getByRole("button", { name: /^Compartir placa de (?!l)/ }),
  ).toHaveCount(10)
})

test("Placa de la línea desde la página del jugador, eligiendo el partido", async ({
  page,
  request,
}) => {
  const { lucas } = await createLeague(request)
  await page.goto(lucas)
  const section = page.getByRole("region", { name: "Placa de un partido" })
  await expect(section).toBeVisible(loading)
  await section.getByRole("combobox", { name: "Partido" }).click()
  await page.getByRole("option", { name: /vs\. Río Uruguay Seguros/ }).click()
  await expect(section.getByRole("button", { name: BUTTON })).toBeVisible()
  await shot(page, "jugador-pagina.png")
  await downloadPlaca(page, "Historia", RUS_STATS, "linea-jugador-historia.png")
  await downloadPlaca(page, "Post", RUS_STATS, "linea-jugador-post.png")
  await page.keyboard.press("Escape")
  // Con el otro partido, la placa cambia.
  await section.getByRole("combobox", { name: "Partido" }).click()
  await page.getByRole("option", { name: /vs\. Tiro Federal/ }).click()
  await downloadPlaca(
    page,
    "Historia",
    CASTF_STATS,
    "linea-jugador-castf-historia.png",
  )
})

test("Un menor no tiene placa de su línea", async ({ page, request }) => {
  const { minor } = await createLeague(request)
  await page.goto(minor)
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Juana C.",
    loading,
  )
  await expect(page.getByRole("region", { name: "Estadísticas" })).toBeVisible()
  await expect(
    page.getByRole("region", { name: "Placa de un partido" }),
  ).toHaveCount(0)
  await expect(
    page.getByRole("button", { name: /Compartir placa/ }),
  ).toHaveCount(0)
})

test("Un partido de solo resultado no tiene placa de jugador", async ({
  page,
  request,
}) => {
  const { resultOnly } = await createLeague(request)
  await page.goto(resultOnly)
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "61 a 60",
    loading,
  )
  // La del resultado sí; de jugadores, ninguna (no hay planilla).
  await expect(
    page.getByRole("button", { name: "Compartir placa del resultado" }),
  ).toBeVisible()
  await expect(page.getByRole("region", { name: /^Planilla de / })).toHaveCount(
    0,
  )
  await expect(
    page.getByRole("button", { name: /Compartir placa/ }),
  ).toHaveCount(1)
})
