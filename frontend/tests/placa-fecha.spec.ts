import { readFile, writeFile } from "node:fs/promises"
import path from "node:path"
import {
  type APIRequestContext,
  expect,
  type Page,
  test,
} from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

// E12.5: desde el torneo público, cualquiera (sin iniciar sesión) genera la placa de una
// fecha completa: el equipo ideal, el MVP de la fecha y el partido más parejo, en
// historia y en post. Los menores salen con nombre e inicial del apellido.

const apiUrl = `${process.env.VITE_API_URL}/api/v1`
// Si se define, las placas para revisar el diseño van ahí (nunca al repo).
const evidenceDir = process.env.EVIDENCE_DIR

test.use({ storageState: { cookies: [], origins: [] } })
// Cada prueba arma su liga por la API (planteles, planillas) y genera PNG grandes.
test.describe.configure({ timeout: 120_000 })
const loading = { timeout: 15_000 }

type Game = {
  id: string
  home: { registration_id: string }
  away: { registration_id: string }
}
type Fixture = { rounds: { name: string; games: Game[] }[] }
type Person = [first: string, last: string, birth: string]

/** Un escudo de dos colores dibujado en el navegador. */
async function drawCrest(page: Page) {
  const base64 = await page.evaluate(() => {
    const canvas = document.createElement("canvas")
    canvas.width = 256
    canvas.height = 256
    const c = canvas.getContext("2d")
    if (!c) throw new Error("Sin canvas")
    c.fillStyle = "#FACC15"
    c.beginPath()
    c.arc(128, 128, 120, 0, Math.PI * 2)
    c.fill()
    c.fillStyle = "#0F766E"
    c.beginPath()
    c.arc(128, 128, 96, 0, Math.PI * 2)
    c.fill()
    c.fillStyle = "#FFFFFF"
    c.font = "bold 80px sans-serif"
    c.textAlign = "center"
    c.fillText("MT", 128, 156)
    return canvas.toDataURL("image/png").split(",")[1]
  })
  return Buffer.from(base64, "base64")
}

/** Una organización con un torneo, sus equipos (con colores, uno con escudo y uno con
 * un nombre que no entra) inscriptos, y una función para cargar un partido entero
 * (alineación, resultado igual a la suma de la planilla y planilla). */
async function createLeague(
  page: Page,
  request: APIRequestContext,
  { sponsor, teams }: { sponsor: boolean; teams: number },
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
  const slug = `fecha-${Math.random().toString(36).substring(2, 10)}`
  await send("/organizations/", { name: "Liga de la fecha", slug })
  const season = await send(`/orgs/${slug}/seasons`, { name: "2026" })
  const category = await send(`/orgs/${slug}/categories`, {
    name: "Primera",
    gender: "male",
  })
  const tournament = await send(`/orgs/${slug}/tournaments`, {
    name: "Liga Empresarial de Básquet de Villa María · Clausura 2026",
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  if (sponsor) await send(`${t}/sponsor`, { name: "Lácteos del Pueblo" }, "put")
  const all: [string, string, string | null][] = [
    ["Maxikiosco Tato", "MKT", "#0F766E"],
    [
      "Club Social, Cultural y Deportivo Río Uruguay Seguros de Villa María",
      "RUS",
      "#C8102E",
    ],
    // Amarillo: la tarjeta del MVP lo oscurece para que el blanco se lea.
    ["Tiro y Gimnasia", "TyG", "#FACC15"],
    // Sin colores: la paleta por defecto.
    ["Balcap", "BAL", null],
  ]
  const teamIds: string[] = []
  for (const [name, short, color] of all.slice(0, teams)) {
    const id = (await send(`/orgs/${slug}/teams`, { name, short_name: short }))
      .id as string
    teamIds.push(id)
    if (color)
      await send(
        `/orgs/${slug}/teams/${id}/brand`,
        { primary_color: color, secondary_color: "#FFFFFF" },
        "patch",
      )
  }
  const crest = await request.put(
    `${apiUrl}/orgs/${slug}/teams/${teamIds[0]}/crest`,
    {
      headers,
      multipart: {
        file: {
          name: "escudo.png",
          mimeType: "image/png",
          buffer: await drawCrest(page),
        },
      },
    },
  )
  expect(crest.ok(), await crest.text()).toBeTruthy()
  const regs = (await send(`${t}/registrations`, { team_ids: teamIds }))
    .data as { id: string }[]
  let jersey = 3

  /** Carga un partido: los cinco de cada lado con sus puntos (en dobles y libres) y
   * algunos rebotes y asistencias; el resultado es la suma de la planilla. */
  const play = async (
    game: Game,
    people: [Person[], Person[]],
    points: [number[], number[]],
  ) => {
    const g = `${t}/games/${game.id}`
    const sides = [game.home.registration_id, game.away.registration_id]
    const roster: string[][] = [[], []]
    for (const [side, reg] of sides.entries()) {
      for (const [first, last, birth] of people[side]) {
        jersey++
        const entry = await send(
          `${t}/registrations/${reg}/roster/new-player`,
          {
            first_name: first,
            last_name: last,
            birth_date: birth,
            document_type: "dni",
            document_number: String(
              Math.floor(10_000_000 + Math.random() * 89_999_999),
            ),
            jersey_number: jersey,
          },
        )
        roster[side].push(entry.id)
      }
      await send(
        `${g}/lineups/${reg}`,
        {
          players: roster[side].map((id) => ({
            roster_entry_id: id,
            starter: true,
          })),
        },
        "put",
      )
    }
    await send(`${g}/status`, { status: "live" })
    const total = (side: number) => points[side].reduce((a, b) => a + b, 0)
    await send(
      `${g}/result`,
      { home_score: total(0), away_score: total(1) },
      "put",
    )
    for (const [side, reg] of sides.entries()) {
      await send(
        `${g}/box-score/${reg}`,
        {
          lines: roster[side].map((id, n) => ({
            roster_entry_id: id,
            two_made: Math.floor(points[side][n] / 2),
            two_attempted: Math.floor(points[side][n] / 2),
            free_made: points[side][n] % 2,
            free_attempted: points[side][n] % 2,
            defensive_rebounds: [8, 3, 2, 1, 0][n],
            assists: [5, 2, 1, 0, 0][n],
          })),
        },
        "put",
      )
    }
    await send(`${g}/status`, { status: "final" })
  }
  return {
    url: `/${slug}/torneos/${tournament.id}`,
    t,
    send,
    regs,
    play,
  }
}

/** Cinco jugadores mayores con un apellido de ejemplo. */
const players = (last: string): Person[] =>
  ["Lucas", "Matías", "Joaquín", "Santino", "Facundo"].map((first) => [
    first,
    last,
    "1995-01-01",
  ])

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

/** Abre el diálogo de la placa de la fecha (si no está abierto), elige el formato,
 * descarga el PNG y devuelve el texto alternativo de la vista previa. */
async function downloadPlaca(
  page: Page,
  { round, title }: { round: string; title: string },
  format: keyof typeof SIZES,
  name: string,
) {
  const dialog = page.getByRole("dialog", { name: title })
  if (!(await dialog.isVisible())) {
    await page
      .getByRole("region", { name: `Premios de ${round}` })
      .getByRole("button", {
        name: `Compartir placa del equipo ideal de ${round}`,
      })
      .click()
  }
  await expect(dialog).toBeVisible()
  await dialog.getByRole("radio", { name: new RegExp(format) }).check()
  // La vista previa, con su texto alternativo, aparece cuando la placa está lista.
  const preview = dialog.getByRole("img", {
    name: new RegExp(`formato ${format.toLowerCase()}`),
  })
  await expect(preview).toBeVisible({ timeout: 20_000 })
  const download = page.waitForEvent("download")
  await dialog.getByRole("button", { name: "Descargar placa" }).click()
  const file = await download
  expect(file.suggestedFilename()).toMatch(
    new RegExp(`^equipo-ideal-.*${format.toLowerCase()}\\.png$`),
  )
  const body = await readFile(await file.path())
  expect(pngSize(body)).toEqual(SIZES[format])
  await test.info().attach(name, { body, contentType: "image/png" })
  if (evidenceDir) await writeFile(path.join(evidenceDir, name), body)
  return (await preview.getAttribute("alt")) ?? ""
}

test("Placa de la fecha en los dos formatos, con un menor y nombres largos", async ({
  page,
  request,
}) => {
  const { url, t, send, regs, play } = await createLeague(page, request, {
    sponsor: true,
    teams: 4,
  })
  const stage = await send(`${t}/stages`, { name: "Fase regular" })
  const group = await send(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: regs.map((r) => r.id) },
  })
  const fixture: Fixture = await send(
    `${t}/groups/${group.id}/fixture/round-robin`,
  )
  const [fecha1] = fixture.rounds
  expect(fecha1.games).toHaveLength(2)
  // El MVP de la fecha es un menor (Tomás Gutiérrez, 31 puntos); el tercero, un
  // nombre que no entra entero.
  const longName = [
    "Juan Bautista Maximiliano",
    "Echeverría Fernández de la Fuente",
    "1994-06-10",
  ] as Person
  await play(
    fecha1.games[0],
    [
      [["Tomás", "Gutiérrez", "2011-03-01"], ...players("Ferreyra").slice(1)],
      players("Barrera"),
    ],
    [
      [31, 14, 10, 8, 7],
      [24, 12, 10, 8, 4],
    ],
  )
  // El más parejo: 61 a 60.
  await play(
    fecha1.games[1],
    [players("Godoy"), [longName, ...players("Rivero").slice(1)]],
    [
      [20, 16, 12, 8, 5],
      [22, 15, 11, 8, 4],
    ],
  )

  await page.goto(url)
  const premios = page.getByRole("region", {
    name: `Premios de ${fecha1.name}`,
  })
  await expect(premios).toBeVisible(loading)
  // El menor, con nombre e inicial, también en el panel.
  await expect(premios.getByRole("listitem").first()).toContainText("Tomás G.")
  await expect(premios).not.toContainText("Gutiérrez")
  if (evidenceDir)
    await premios.screenshot({
      path: path.join(evidenceDir, "torneo-boton-placa.png"),
    })
  // La segunda fecha no se jugó: no tiene premios ni placa.
  await expect(
    page.getByRole("button", { name: /^Compartir placa del equipo ideal/ }),
  ).toHaveCount(1)

  const placa = { round: fecha1.name, title: "Placa de la fecha" }
  const alt = await downloadPlaca(page, placa, "Historia", "fecha-historia.png")
  expect(alt).toContain("Placa del equipo ideal de la fecha")
  expect(alt).toContain(`Fase regular · ${fecha1.name}`)
  // El equipo de cada uno depende del fixture: se mira el nombre y la valoración.
  expect(alt).toMatch(
    /1\. Tomás G\. \([^)]+\), 44 de valoración, MVP de la fecha/,
  )
  expect(alt).not.toContain("Gutiérrez")
  expect(alt).toContain(`3. ${longName[0]} ${longName[1]}`)
  expect(alt).toMatch(/El partido más parejo: .+ 61, .+ 60/)
  await downloadPlaca(page, placa, "Post", "fecha-post.png")
  await page.keyboard.press("Escape")
  await expect(page.getByRole("dialog")).toBeHidden()
})

test("Placa de la ronda en eliminación, sin sponsor", async ({
  page,
  request,
}) => {
  const { url, t, send, regs, play } = await createLeague(page, request, {
    sponsor: false,
    teams: 2,
  })
  const stage = await send(`${t}/stages`, { name: "Fase final" })
  const group = await send(`${t}/stages/${stage.id}/groups`, {
    name: "Copa de Oro",
    format: "knockout",
    slots: { registration_ids: regs.map((r) => r.id) },
  })
  const bracket: Fixture = await send(
    `${t}/groups/${group.id}/fixture/knockout`,
  )
  const [final] = bracket.rounds
  expect(final.games).toHaveLength(1)
  await play(
    final.games[0],
    [players("Paz"), players("Rivero")],
    [
      [26, 18, 9, 6, 4],
      [21, 17, 12, 6, 2],
    ],
  )

  await page.goto(url)
  const premios = page.getByRole("region", {
    name: `Premios de ${final.name}`,
  })
  await expect(
    premios.getByRole("heading", { name: "Equipo ideal de la ronda" }),
  ).toBeVisible(loading)
  const placa = { round: final.name, title: "Placa de la ronda" }
  const alt = await downloadPlaca(page, placa, "Historia", "ronda-historia.png")
  expect(alt).toContain("Placa del equipo ideal de la ronda")
  expect(alt).toContain(`Fase final · Copa de Oro · ${final.name}`)
  expect(alt).toMatch(
    /1\. Lucas Paz \([^)]+\), 39 de valoración, MVP de la ronda/,
  )
  await downloadPlaca(page, placa, "Post", "ronda-post.png")
})
