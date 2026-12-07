import { readFile, writeFile } from "node:fs/promises"
import path from "node:path"
import {
  type APIRequestContext,
  expect,
  type Page,
  test,
} from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

// E11.7: desde la tabla pública de un cuadro todos contra todos, cualquiera (sin iniciar
// sesión) genera la placa de la tabla en historia y en post.

const apiUrl = `${process.env.VITE_API_URL}/api/v1`
// Si se define, las placas para revisar el diseño van ahí (nunca al repo).
const evidenceDir = process.env.EVIDENCE_DIR

test.use({ storageState: { cookies: [], origins: [] } })
// Cada prueba arma su liga por la API (doce equipos, dos fechas) y genera PNG grandes.
test.describe.configure({ timeout: 120_000 })
const loading = { timeout: 15_000 }

// Doce equipos con nombres largos: los que no entran en una línea van con la sigla.
const TEAMS: Array<[string, string]> = [
  ["Maxikiosco Tato", "MKT"],
  ["Tiro Federal y Gimnasia", "CASTF"],
  [
    "Club Social, Cultural y Deportivo Río Uruguay Seguros de Villa María",
    "RUS",
  ],
  ["Club Atlético y Biblioteca Sarmiento de Leones", "CAS"],
  ["Asociación Deportiva Atenas de Córdoba", "ATE"],
  ["Sociedad Sportiva Devoto", "SSD"],
  ["Club Atlético Alumni de Villa María", "ALU"],
  ["Asociación Mutual y Deportiva Unión Central Villa María", "UCE"],
  ["Club Atlético Ameghino de Villa María", "AME"],
  ["Club Deportivo Universitario de Villa María", "UNI"],
  ["Club Atlético Rivadavia de Villa Nueva", "RIV"],
  ["Balcap", "BAL"],
  // Para la tabla de más de doce.
  ["Club Atlético Unión de Arroyito", "UNA"],
  ["Sport Club Cañadense", "SCC"],
  ["Club Atlético General Paz Juniors", "GPJ"],
  ["Asociación Atlética Estudiantes de Río Cuarto", "EST"],
]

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

type Fixture = {
  rounds: { name: string; games: { id: string }[] }[]
}

/** Una liga por la API: `teams` equipos en la fase regular, con `complete` fechas
 * terminadas y, si `half`, un partido de la siguiente. Con `zones`, la fase final toma
 * puestos de la tabla (Copa de Oro, Copa de Plata y Descenso). */
async function createLeague(
  page: Page,
  request: APIRequestContext,
  {
    teams: count,
    complete,
    half = false,
    zones = false,
    sponsor = false,
  }: {
    teams: number
    complete: number
    half?: boolean
    zones?: boolean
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
  const slug = `tabla-${Math.random().toString(36).substring(2, 10)}`
  await send("/organizations/", { name: "Liga de la tabla", slug })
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
  if (sponsor) {
    await send(`${t}/sponsor`, { name: "Lácteos del Pueblo" }, "put")
  }
  const ids: string[] = []
  for (const [name, short] of TEAMS.slice(0, count)) {
    ids.push(
      (await send(`/orgs/${slug}/teams`, { name, short_name: short })).id,
    )
  }
  // Maxikiosco Tato con escudo; Tiro Federal con colores; el resto, los de defecto.
  await send(
    `/orgs/${slug}/teams/${ids[0]}/brand`,
    { primary_color: "#0F766E", secondary_color: "#FACC15" },
    "patch",
  )
  const crest = await request.put(
    `${apiUrl}/orgs/${slug}/teams/${ids[0]}/crest`,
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
    `/orgs/${slug}/teams/${ids[1]}/brand`,
    { primary_color: "#C8102E", secondary_color: "#FFFFFF" },
    "patch",
  )
  const regs = (await send(`${t}/registrations`, { team_ids: ids })).data as {
    id: string
  }[]
  const stage = await send(`${t}/stages`, { name: "Fase regular" })
  const group = await send(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: regs.map((r) => r.id) },
  })
  const fixture = (await send(
    `${t}/groups/${group.id}/fixture/round-robin`,
  )) as Fixture
  if (zones) {
    const from = (first: number, last: number) => ({
      source_group_id: group.id,
      from_position: first,
      to_position: last,
    })
    const final = await send(`${t}/stages`, { name: "Fase final" })
    for (const [name, first, last] of [
      ["Copa de Oro", 1, 4],
      ["Copa de Plata", 5, 8],
    ] as const) {
      await send(`${t}/stages/${final.id}/groups`, {
        name,
        format: "knockout",
        slots: from(first, last),
      })
    }
    const descenso = await send(`${t}/stages`, { name: "Descenso" })
    await send(`${t}/stages/${descenso.id}/groups`, {
      name: "Descenso",
      format: "round_robin",
      slots: from(count - 1, count),
    })
  }
  // Resultados variados, para que la tabla no quede empatada.
  const result = (gameId: string, n: number) =>
    send(
      `${t}/games/${gameId}/result`,
      n % 3 === 0
        ? { home_score: 58 + n, away_score: 71 }
        : { home_score: 80 - n, away_score: 62 },
      "put",
    )
  let n = 0
  for (const round of fixture.rounds.slice(0, complete)) {
    for (const game of round.games) await result(game.id, n++)
  }
  if (half) await result(fixture.rounds[complete].games[0].id, n++)
  return {
    url: `/${slug}/torneos/${tournament.id}`,
    lastRound: fixture.rounds[complete - 1]?.name,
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

/** Abre el diálogo, elige el formato y descarga la placa. Devuelve la vista previa. */
async function downloadPlaca(
  page: Page,
  format: keyof typeof SIZES,
  name: string,
) {
  const dialog = page.getByRole("dialog", { name: "Placa de la tabla" })
  if (!(await dialog.isVisible())) {
    await page
      .getByRole("button", {
        name: "Compartir placa de la tabla de Fase regular",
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
  expect(file.suggestedFilename()).toBe(
    `tabla-fase-regular-${format.toLowerCase()}.png`,
  )
  const body = await readFile(await file.path())
  expect(pngSize(body)).toEqual(SIZES[format])
  await test.info().attach(name, { body, contentType: "image/png" })
  if (evidenceDir) await writeFile(path.join(evidenceDir, name), body)
  return preview
}

async function openStandings(page: Page, url: string) {
  await page.goto(url)
  await page.getByRole("tab", { name: "Posiciones" }).click()
  await expect(
    page.getByRole("region", { name: "Tabla de Fase regular" }),
  ).toBeVisible(loading)
}

test("Placa de una tabla de doce equipos con zonas, en historia y post", async ({
  page,
  request,
}) => {
  const { url, lastRound } = await createLeague(page, request, {
    teams: 12,
    complete: 2,
    zones: true,
    sponsor: true,
  })
  await openStandings(page, url)
  const story = await downloadPlaca(page, "Historia", "tabla-12-historia.png")
  // El escudo se pudo leer.
  await expect(
    page.getByRole("dialog").getByText(/No pudimos cargar/),
  ).toHaveCount(0)
  // La fecha, las zonas y los doce equipos.
  await expect(story).toHaveAccessibleName(
    new RegExp(`Fase regular, Después de la ${lastRound}.`),
  )
  await expect(story).toHaveAccessibleName(
    /Zonas: 1° a 4° · Copa de Oro; 5° a 8° · Copa de Plata; 11° y 12° · Descenso/,
  )
  for (const [name] of TEAMS.slice(0, 12)) {
    await expect(story).toHaveAccessibleName(new RegExp(`° ${name}, `))
  }
  await downloadPlaca(page, "Post", "tabla-12-post.png")
})

test("Con más de doce equipos, la tabla entra entera", async ({
  page,
  request,
}) => {
  const { url } = await createLeague(page, request, {
    teams: 16,
    complete: 1,
  })
  await openStandings(page, url)
  const story = await downloadPlaca(page, "Historia", "tabla-16-historia.png")
  for (const [name] of TEAMS) {
    await expect(story).toHaveAccessibleName(new RegExp(`° ${name}, `))
  }
  await downloadPlaca(page, "Post", "tabla-16-post.png")
})

test("Placa de una tabla a mitad de una fecha y sin zonas", async ({
  page,
  request,
}) => {
  const { url } = await createLeague(page, request, {
    teams: 4,
    complete: 1,
    half: true,
  })
  await openStandings(page, url)
  const story = await downloadPlaca(page, "Historia", "tabla-4-historia.png")
  // A mitad de la fecha, la tabla no es "después de" ninguna.
  await expect(story).not.toHaveAccessibleName(/Después de/)
  await expect(story).not.toHaveAccessibleName(/Zonas/)
  await downloadPlaca(page, "Post", "tabla-4-post.png")
})

test("Una tabla sin partidos jugados no tiene placa", async ({
  page,
  request,
}) => {
  const { url } = await createLeague(page, request, { teams: 4, complete: 0 })
  await openStandings(page, url)
  await expect(
    page.getByRole("button", { name: /Compartir placa de la tabla/ }),
  ).toHaveCount(0)
})
