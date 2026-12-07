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

// E11.9: desde el fixture público, cualquiera (sin iniciar sesión) genera la placa de la
// previa de una fecha o ronda que se viene, en historia y en post.

const apiUrl = `${process.env.VITE_API_URL}/api/v1`
// Si se define, las placas para revisar el diseño van ahí (nunca al repo).
const evidenceDir = process.env.EVIDENCE_DIR

test.use({ storageState: { cookies: [], origins: [] } })
// Cada prueba arma su liga por la API y genera PNG grandes.
test.describe.configure({ timeout: 90_000 })
const loading = { timeout: 15_000 }

type Game = { id: string }
type Fixture = { rounds: { name: string; games: Game[] }[] }

/** Un escudo de dos colores dibujado en el navegador, como PNG. */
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
    c.font = "bold 72px sans-serif"
    c.textAlign = "center"
    c.fillText("MT", 128, 152)
    return canvas.toDataURL("image/png").split(",")[1]
  })
  return Buffer.from(base64, "base64")
}

const LIGA: Array<[string, string]> = [
  ["Maxikiosco Tato", "MKT"],
  ["Tiro Federal y Gimnasia", "TyG"],
  [
    "Club Social, Cultural y Deportivo Río Uruguay Seguros de Villa María",
    "RUS",
  ],
  ["Balcap", "BAL"],
  ["Racing de Villa Nueva", "RVN"],
  ["Sportivo Atlético Pozo del Molle", "SAPM"],
  ["Ameghino", "AME"],
  ["Unión Central", "UC"],
  ["Alumni", "ALU"],
  ["Sparta", "SPA"],
  ["Rivadavia", "RIV"],
  ["Hindú de Arroyito", "HIN"],
  ["Argentino de Marcos Juárez", "AMJ"],
  ["Bell Ville Básquet", "BVB"],
  ["San Martín de Etruria", "SME"],
  ["La Playosa", "LPY"],
]

/** Una organización con un torneo, `teams` equipos de la liga (Maxikiosco Tato con
 * escudo y colores) y la fase regular todos contra todos con el fixture armado. */
async function createLeague(
  page: Page,
  request: APIRequestContext,
  { teams, sponsor = false }: { teams: number; sponsor?: boolean },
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
  const slug = `previa-${Math.random().toString(36).substring(2, 10)}`
  await send("/organizations/", { name: "Liga de la previa", slug })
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
  if (sponsor) await send(`${t}/sponsor`, { name: "Lácteos del Pueblo" }, "put")
  const teamIds: string[] = []
  for (const [name, short] of LIGA.slice(0, teams)) {
    teamIds.push(
      (await send(`/orgs/${slug}/teams`, { name, short_name: short })).id,
    )
  }
  await send(
    `/orgs/${slug}/teams/${teamIds[0]}/brand`,
    { primary_color: "#0F766E", secondary_color: "#FACC15" },
    "patch",
  )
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
  await send(
    `/orgs/${slug}/teams/${teamIds[1]}/brand`,
    { primary_color: "#C8102E", secondary_color: "#FFFFFF" },
    "patch",
  )
  const regs = (await send(`${t}/registrations`, { team_ids: teamIds }))
    .data as { id: string; team: { id: string } }[]
  const byTeam = new Map(regs.map((r) => [r.team.id, r.id]))
  const stage = await send(`${t}/stages`, { name: "Fase regular" })
  const group = await send(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: teamIds.map((id) => byTeam.get(id)) },
  })
  const fixture: Fixture = await send(
    `${t}/groups/${group.id}/fixture/round-robin`,
  )
  const venues: string[] = []
  for (const name of [
    "Sociedad Sportiva Devoto (SSD)",
    "Polideportivo Municipal Guillermo Evans",
  ]) {
    venues.push(
      (
        await send(`/orgs/${slug}/venues`, {
          name,
          address: "Bv. 25 de Mayo 450",
          city: "Villa María",
          province: "Córdoba",
        })
      ).id,
    )
  }
  const schedule = (
    game: Game,
    scheduledAt: string,
    venue: string | null = null,
  ) =>
    send(
      `${t}/games/${game.id}`,
      { scheduled_at: scheduledAt, venue_id: venue },
      "patch",
    )
  return {
    slug,
    t,
    send,
    url: `/${slug}/torneos/${tournament.id}`,
    groupId: group.id as string,
    stageId: stage.id as string,
    fixture,
    venues,
    schedule,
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

/** Abre el diálogo de la previa de `round` (dentro de `scope`), elige el formato y
 * descarga la placa. Devuelve el texto alternativo de la vista previa. */
async function downloadPreview(
  page: Page,
  scope: Locator,
  round: string,
  format: keyof typeof SIZES,
  name: string,
) {
  const dialog = page.getByRole("dialog", { name: "Placa de la previa" })
  if (!(await dialog.isVisible())) {
    await scope
      .getByRole("button", {
        name: `Compartir placa de la previa de ${round}`,
        exact: true,
      })
      .click()
  }
  await expect(dialog).toBeVisible()
  await dialog.getByRole("radio", { name: new RegExp(format) }).check()
  const preview = dialog.getByRole("img", {
    name: new RegExp(`formato ${format.toLowerCase()}`),
  })
  await expect(preview).toBeVisible({ timeout: 20_000 })
  const download = page.waitForEvent("download")
  await dialog.getByRole("button", { name: "Descargar placa" }).click()
  const file = await download
  expect(file.suggestedFilename()).toMatch(
    new RegExp(`^previa-.*-${format.toLowerCase()}\\.png$`),
  )
  const body = await readFile(await file.path())
  expect(pngSize(body)).toEqual(SIZES[format])
  await test.info().attach(name, { body, contentType: "image/png" })
  if (evidenceDir) await writeFile(path.join(evidenceDir, name), body)
  return (await preview.getAttribute("alt")) ?? ""
}

test("Placa de la previa de una fecha: dos días, un partido a confirmar y la fecha libre", async ({
  page,
  request,
}) => {
  const { url, fixture, venues, schedule } = await createLeague(page, request, {
    teams: 7,
    sponsor: true,
  })
  // El tercero queda sin día ni hora: "A confirmar".
  const [first, second] = fixture.rounds[0].games
  await schedule(first, "2027-03-06T21:00:00", venues[0])
  await schedule(second, "2027-03-06T19:30:00", venues[1])
  // La segunda fecha, entera en un día y sin sede.
  for (const [n, game] of fixture.rounds[1].games.entries()) {
    await schedule(game, `2027-03-13T${19 + n}:00:00`)
  }

  await page.goto(url)
  const regular = page.getByRole("region", { name: "Partidos de Fase regular" })
  await expect(
    regular.getByRole("button", {
      name: "Compartir placa de la previa de Fecha 1",
    }),
  ).toBeVisible(loading)
  // La fecha libre, también en el fixture.
  await expect(regular.getByText(/^Libre:/).first()).toBeVisible()

  const alt = await downloadPreview(
    page,
    regular,
    "Fecha 1",
    "Historia",
    "previa-fecha-historia.png",
  )
  expect(alt).toContain("Fase regular · Fecha 1")
  // Por día y hora: primero el de las 19:30; el que no tiene horario, al final.
  expect(alt).toMatch(/sábado 6 de marzo, 19:30: .*sábado 6 de marzo, 21:00:/)
  expect(alt).toMatch(/A confirmar: [^.]+ vs\. [^.]+\. Libre: /)
  expect(alt).toContain("Polideportivo Municipal Guillermo Evans")
  await downloadPreview(
    page,
    regular,
    "Fecha 1",
    "Post",
    "previa-fecha-post.png",
  )
  await page.keyboard.press("Escape")
  await expect(page.getByRole("dialog")).toBeHidden()

  // Un solo día, sin sede.
  const alt2 = await downloadPreview(
    page,
    regular,
    "Fecha 2",
    "Historia",
    "previa-un-dia-historia.png",
  )
  expect(alt2).not.toContain("A confirmar")
  await downloadPreview(
    page,
    regular,
    "Fecha 2",
    "Post",
    "previa-un-dia-post.png",
  )
})

test("Placa de la previa de una ronda de eliminación con cupos sin equipo", async ({
  page,
  request,
}) => {
  const { url, t, send, groupId, schedule, venues } = await createLeague(
    page,
    request,
    { teams: 4 },
  )
  const final = await send(`${t}/stages`, { name: "Fase final" })
  const gold = await send(`${t}/stages/${final.id}/groups`, {
    name: "Copa de Oro",
    format: "knockout",
    third_place: true,
    slots: { source_group_id: groupId, from_position: 1, to_position: 4 },
  })
  const bracket: Fixture = await send(`${t}/groups/${gold.id}/fixture/knockout`)
  const semis = bracket.rounds.find((r) => r.name === "Semifinal")
  if (!semis) throw new Error("Sin semifinal")
  await schedule(semis.games[0], "2027-04-10T20:00:00", venues[0])

  await page.goto(url)
  const copa = page.getByRole("region", { name: "Partidos de Copa de Oro" })
  await expect(
    copa.getByRole("button", {
      name: "Compartir placa de la previa de Semifinal",
    }),
  ).toBeVisible(loading)
  const alt = await downloadPreview(
    page,
    copa,
    "Semifinal",
    "Historia",
    "previa-eliminacion-historia.png",
  )
  expect(alt).toContain("Fase final · Copa de Oro · Semifinal")
  expect(alt).toContain("1° de Fase regular vs. 4° de Fase regular")
  expect(alt).toContain(
    "A confirmar: 2° de Fase regular vs. 3° de Fase regular",
  )
  expect(alt).not.toContain("Libre")
  await downloadPreview(
    page,
    copa,
    "Semifinal",
    "Post",
    "previa-eliminacion-post.png",
  )
  await page.keyboard.press("Escape")
  await expect(page.getByRole("dialog")).toBeHidden()

  // La final, con los ganadores de los cruces.
  const altFinal = await downloadPreview(
    page,
    copa,
    "Final",
    "Historia",
    "previa-final-historia.png",
  )
  expect(altFinal).toContain("Ganador del cruce 1 vs. Ganador del cruce 2")
})

test("Placa de la previa con ocho partidos: en el post, los que no entran se cuentan", async ({
  page,
  request,
}) => {
  const { url, fixture, venues, schedule } = await createLeague(page, request, {
    teams: 16,
  })
  for (const [n, game] of fixture.rounds[0].games.entries()) {
    await schedule(
      game,
      `2027-03-${n < 4 ? "06" : "07"}T${18 + (n % 4)}:30:00`,
      venues[n % 2],
    )
  }
  await page.goto(url)
  const regular = page.getByRole("region", { name: "Partidos de Fase regular" })
  const alt = await downloadPreview(
    page,
    regular,
    "Fecha 1",
    "Historia",
    "previa-ocho-historia.png",
  )
  expect(alt).not.toContain("partidos más")
  const altPost = await downloadPreview(
    page,
    regular,
    "Fecha 1",
    "Post",
    "previa-ocho-post.png",
  )
  expect(altPost).toContain("Y 2 partidos más")
})

test("Placa de la previa de una ronda de muchos partidos con cupos sin equipo", async ({
  page,
  request,
}) => {
  const { url, t, send, groupId } = await createLeague(page, request, {
    teams: 8,
  })
  // Cuartos de final al mejor de 3: doce partidos, los cupos sin equipo todavía.
  const final = await send(`${t}/stages`, { name: "Playoffs" })
  const gold = await send(`${t}/stages/${final.id}/groups`, {
    name: "Copa de Oro",
    format: "knockout",
    best_of: 3,
    slots: { source_group_id: groupId, from_position: 1, to_position: 8 },
  })
  await send(`${t}/groups/${gold.id}/fixture/knockout`)
  await page.goto(url)
  const copa = page.getByRole("region", { name: "Partidos de Copa de Oro" })
  await expect(
    copa.getByRole("button", {
      name: "Compartir placa de la previa de Cuartos de final",
    }),
  ).toBeVisible(loading)
  const alt = await downloadPreview(
    page,
    copa,
    "Cuartos de final",
    "Historia",
    "previa-cuartos-historia.png",
  )
  expect(alt).toContain(
    "A confirmar: 1° de Fase regular vs. 8° de Fase regular",
  )
  expect(alt).toContain("Y 4 partidos más")
  await downloadPreview(
    page,
    copa,
    "Cuartos de final",
    "Post",
    "previa-cuartos-post.png",
  )
})

test("Una fecha ya jugada no tiene placa de la previa", async ({
  page,
  request,
}) => {
  const { url, t, send, fixture } = await createLeague(page, request, {
    teams: 4,
  })
  for (const game of fixture.rounds[0].games) {
    await send(
      `${t}/games/${game.id}/result`,
      { home_score: 70, away_score: 60 },
      "put",
    )
  }
  await page.goto(url)
  const regular = page.getByRole("region", { name: "Partidos de Fase regular" })
  await expect(
    regular.getByRole("button", {
      name: "Compartir placa de la previa de Fecha 2",
    }),
  ).toBeVisible(loading)
  await expect(
    regular.getByRole("button", {
      name: "Compartir placa de la previa de Fecha 1",
    }),
  ).toHaveCount(0)
})
