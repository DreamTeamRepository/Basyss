import { readFile, writeFile } from "node:fs/promises"
import path from "node:path"
import {
  type APIRequestContext,
  expect,
  type Page,
  test,
} from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

// E11.5: desde la página pública de un partido terminado, cualquiera (sin iniciar sesión)
// genera la placa del resultado en historia y en post, y la descarga o la comparte.

const apiUrl = `${process.env.VITE_API_URL}/api/v1`
// Si se define, las placas para revisar el diseño van ahí (nunca al repo).
const evidenceDir = process.env.EVIDENCE_DIR

test.use({ storageState: { cookies: [], origins: [] } })
// Cada prueba arma su liga por la API (planteles, planilla) y genera PNG grandes.
test.describe.configure({ timeout: 90_000 })
// La primera lectura del partido puede tardar con varias pruebas en paralelo.
const loading = { timeout: 15_000 }

type Game = {
  id: string
  home: { label: string; registration_id: string }
  away: { label: string; registration_id: string }
}

/** Un PNG dibujado en el navegador: un escudo de dos colores o el logo de un sponsor. */
async function drawPng(page: Page, kind: "crest" | "logo") {
  const base64 = await page.evaluate((kind) => {
    const canvas = document.createElement("canvas")
    canvas.width = 256
    canvas.height = 256
    const c = canvas.getContext("2d")
    if (!c) throw new Error("Sin canvas")
    if (kind === "crest") {
      c.fillStyle = "#FACC15"
      c.beginPath()
      c.moveTo(128, 8)
      c.lineTo(240, 48)
      c.lineTo(224, 168)
      c.lineTo(128, 248)
      c.lineTo(32, 168)
      c.lineTo(16, 48)
      c.closePath()
      c.fill()
      c.fillStyle = "#0F766E"
      c.beginPath()
      c.moveTo(128, 30)
      c.lineTo(218, 62)
      c.lineTo(204, 160)
      c.lineTo(128, 224)
      c.lineTo(52, 160)
      c.lineTo(38, 62)
      c.closePath()
      c.fill()
      c.fillStyle = "#FFFFFF"
      c.font = "bold 72px sans-serif"
      c.textAlign = "center"
      c.fillText("MT", 128, 150)
    } else {
      c.fillStyle = "#1D4ED8"
      c.beginPath()
      c.arc(128, 128, 120, 0, Math.PI * 2)
      c.fill()
      c.fillStyle = "#FFFFFF"
      c.font = "bold 110px sans-serif"
      c.textAlign = "center"
      c.fillText("LE", 128, 166)
    }
    return canvas.toDataURL("image/png").split(",")[1]
  }, kind)
  return Buffer.from(base64, "base64")
}

/** Una liga por la API: cuatro equipos (uno con escudo y colores), la fase regular y
 * tres partidos terminados: uno con planilla (con MVP), uno de solo resultado y un W.O.
 * Con `sponsor`, el torneo tiene sponsor con logo. */
async function createLeague(
  page: Page,
  request: APIRequestContext,
  { sponsor }: { sponsor: boolean },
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
  const upload = async (url: string, buffer: Buffer) => {
    const r = await request.put(`${apiUrl}${url}`, {
      headers,
      multipart: {
        file: { name: "imagen.png", mimeType: "image/png", buffer },
      },
    })
    expect(r.ok(), await r.text()).toBeTruthy()
  }
  const slug = `placas-${Math.random().toString(36).substring(2, 10)}`
  await send("/organizations/", { name: "Liga de las placas", slug })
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
    await upload(`${t}/sponsor/logo`, await drawPng(page, "logo"))
  }
  const teams: Record<string, string> = {}
  for (const [name, short] of [
    ["Maxikiosco Tato", "MKT"],
    // En dos líneas.
    ["Tiro Federal y Gimnasia", "CASTF"],
    // No entra ni en dos líneas: va la sigla.
    [
      "Club Social, Cultural y Deportivo Río Uruguay Seguros de Villa María",
      "RUS",
    ],
    ["Balcap", "BAL"],
  ]) {
    teams[short] = (
      await send(`/orgs/${slug}/teams`, { name, short_name: short })
    ).id
  }
  // Maxikiosco Tato con escudo y colores; los demás, con la sigla sobre el color.
  await send(
    `/orgs/${slug}/teams/${teams.MKT}/brand`,
    { primary_color: "#0F766E", secondary_color: "#FACC15" },
    "patch",
  )
  await upload(
    `/orgs/${slug}/teams/${teams.MKT}/crest`,
    await drawPng(page, "crest"),
  )
  await send(
    `/orgs/${slug}/teams/${teams.CASTF}/brand`,
    { primary_color: "#C8102E", secondary_color: "#FFFFFF" },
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

  // Con planilla: Maxikiosco Tato contra el del nombre largo. El MVP, Lucas Ferreyra.
  const withBox = between("MKT", "CASTF")
  const g = `${t}/games/${withBox.id}`
  const roster: Record<string, string[]> = {}
  for (const [index, side] of [withBox.home, withBox.away].entries()) {
    const id = side.registration_id
    roster[id] = []
    for (let n = 1; n <= 5; n++) {
      const mvp = id === reg("MKT") && n === 1
      const entry = await send(`${t}/registrations/${id}/roster/new-player`, {
        first_name: mvp ? "Lucas" : "Jugador",
        last_name: mvp ? "Ferreyra" : `E${index + 1}N${n}`,
        birth_date: "1995-01-01",
        document_type: "dni",
        document_number: String(
          Math.floor(10_000_000 + Math.random() * 89_999_999),
        ),
        jersey_number: n,
      })
      roster[id].push(entry.id)
    }
    await send(
      `${g}/lineups/${id}`,
      {
        players: roster[id].map((rosterId) => ({
          roster_entry_id: rosterId,
          starter: true,
        })),
      },
      "put",
    )
  }
  await send(`${g}/status`, { status: "live" })
  const mktHome = withBox.home.registration_id === reg("MKT")
  const [mkt, castf] = [74, 68]
  await send(
    `${g}/result`,
    {
      home_score: mktHome ? mkt : castf,
      away_score: mktHome ? castf : mkt,
    },
    "put",
  )
  for (const id of [reg("MKT"), reg("CASTF")]) {
    const isMkt = id === reg("MKT")
    // Los puntos: todos en dobles y libres, para que la planilla sume el resultado.
    const points = isMkt ? [31, 13, 12, 10, 8] : [20, 16, 12, 10, 10]
    await send(
      `${g}/box-score/${id}`,
      {
        lines: roster[id].map((rosterId, n) => ({
          roster_entry_id: rosterId,
          two_made: Math.floor(points[n] / 2),
          two_attempted: Math.floor(points[n] / 2) + 2,
          free_made: points[n] % 2,
          free_attempted: points[n] % 2,
          defensive_rebounds: isMkt && n === 0 ? 12 : 3,
          assists: isMkt && n === 0 ? 5 : 1,
        })),
      },
      "put",
    )
  }
  await send(`${g}/status`, { status: "final" })

  // De solo resultado, sin planilla: Río Uruguay Seguros y Balcap.
  const resultOnly = between("RUS", "BAL")
  await send(
    `${t}/games/${resultOnly.id}/result`,
    { home_score: 61, away_score: 60 },
    "put",
  )

  // W.O.: Balcap no se presentó contra Maxikiosco Tato.
  const forfeit = between("MKT", "BAL")
  await send(
    `${t}/games/${forfeit.id}/result`,
    {
      outcome: "forfeit",
      loser_side: forfeit.home.registration_id === reg("BAL") ? "home" : "away",
    },
    "put",
  )

  const gameUrl = (game: Game) =>
    `/${slug}/torneos/${tournament.id}/partidos/${game.id}`
  return {
    withBox: gameUrl(withBox),
    resultOnly: gameUrl(resultOnly),
    forfeit: gameUrl(forfeit),
    pending: gameUrl(between("CASTF", "RUS")),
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

/** Abre el diálogo, elige el formato y descarga la placa. Devuelve el PNG. */
async function downloadPlaca(
  page: Page,
  format: keyof typeof SIZES,
  name: string,
) {
  const dialog = page.getByRole("dialog", { name: "Placa del resultado" })
  if (!(await dialog.isVisible())) {
    await page
      .getByRole("button", { name: "Compartir placa del resultado" })
      .click()
  }
  await expect(dialog).toBeVisible()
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
  expect(file.suggestedFilename()).toMatch(
    new RegExp(`^resultado-.*-${format.toLowerCase()}\\.png$`),
  )
  const body = await readFile(await file.path())
  expect(pngSize(body)).toEqual(SIZES[format])
  await test.info().attach(name, { body, contentType: "image/png" })
  if (evidenceDir) await writeFile(path.join(evidenceDir, name), body)
  return body
}

test("Placa del resultado con sponsor, escudo y MVP, en historia y post", async ({
  page,
  request,
}) => {
  const { withBox } = await createLeague(page, request, { sponsor: true })
  await page.goto(withBox)
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    /74 a 68|68 a 74/,
    loading,
  )
  // Que la planilla ya esté, para que la placa tenga el MVP.
  await expect(
    page.getByRole("region", { name: /^Planilla de / }).first(),
  ).toBeVisible(loading)
  await downloadPlaca(page, "Historia", "resultado-sponsor-historia.png")
  const dialog = page.getByRole("dialog", { name: "Placa del resultado" })
  // El escudo y el logo se pudieron leer (con CORS, como del CDN).
  await expect(dialog.getByText(/No pudimos cargar/)).toHaveCount(0)
  await expect(
    dialog.getByRole("img", { name: /MVP: Lucas Ferreyra, 31 PTS/ }),
  ).toBeVisible()
  await downloadPlaca(page, "Post", "resultado-sponsor-post.png")
  // El diálogo, para revisar el diseño.
  const body = await page.screenshot()
  await test.info().attach("dialogo.png", { body, contentType: "image/png" })
  if (evidenceDir) await writeFile(path.join(evidenceDir, "dialogo.png"), body)
})

test("Placa de un partido de solo resultado, sin sponsor ni MVP", async ({
  page,
  request,
}) => {
  const { resultOnly } = await createLeague(page, request, { sponsor: false })
  await page.goto(resultOnly)
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "61 a 60",
    loading,
  )
  await downloadPlaca(page, "Historia", "resultado-sin-sponsor-historia.png")
  const dialog = page.getByRole("dialog", { name: "Placa del resultado" })
  await expect(
    dialog.getByRole("img", { name: /Placa del resultado/ }),
  ).not.toHaveAccessibleName(/MVP/)
  await downloadPlaca(page, "Post", "resultado-sin-sponsor-post.png")
})

test("Placa de un W.O.", async ({ page, request }) => {
  const { forfeit } = await createLeague(page, request, { sponsor: false })
  await page.goto(forfeit)
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "20 a 0",
    loading,
  )
  await downloadPlaca(page, "Historia", "resultado-wo-historia.png")
  await expect(
    page.getByRole("dialog").getByRole("img", { name: /\(W\.O\.\)/ }),
  ).toBeVisible()
})

test("Si el escudo o el logo no se pueden leer, la placa sale igual", async ({
  page,
  request,
}) => {
  const { withBox } = await createLeague(page, request, { sponsor: true })
  // Como un bucket sin CORS: falla la lectura de las imágenes para la placa.
  await page.route(/\/media\/.*placa=1/, (route) => route.abort())
  await page.goto(withBox)
  await expect(
    page.getByRole("region", { name: /^Planilla de / }).first(),
  ).toBeVisible(loading)
  await downloadPlaca(page, "Historia", "resultado-sin-imagenes-historia.png")
  await expect(
    page.getByRole("dialog").getByText(/No pudimos cargar algunas imágenes/),
  ).toBeVisible()
})

test("Un partido sin jugar no tiene placa", async ({ page, request }) => {
  const { pending } = await createLeague(page, request, { sponsor: false })
  await page.goto(pending)
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "vs.",
    loading,
  )
  await expect(
    page.getByRole("button", { name: "Compartir placa del resultado" }),
  ).toHaveCount(0)
})

test("En el celular, la placa se comparte como archivo y sin título", async ({
  page,
  request,
}) => {
  const { resultOnly } = await createLeague(page, request, { sponsor: true })
  // Un celular con Web Share de archivos: se guarda lo que se compartió.
  await page.addInitScript(() => {
    const shared: unknown[] = []
    Object.assign(window, { __shared: shared })
    const matchMedia = window.matchMedia.bind(window)
    window.matchMedia = (query: string) =>
      query === "(pointer: coarse)"
        ? ({ ...matchMedia(query), matches: true } as MediaQueryList)
        : matchMedia(query)
    navigator.canShare = (data?: ShareData) => Boolean(data?.files?.length)
    navigator.share = async (data?: ShareData) => {
      const file = data?.files?.[0]
      shared.push({
        keys: Object.keys(data ?? {}),
        name: file?.name,
        type: file?.type,
        bytes: file ? Array.from(new Uint8Array(await file.arrayBuffer())) : [],
      })
    }
  })
  await page.goto(resultOnly)
  await page
    .getByRole("button", { name: "Compartir placa del resultado" })
    .click()
  const dialog = page.getByRole("dialog", { name: "Placa del resultado" })
  await expect(
    dialog.getByRole("img", { name: /formato historia/ }),
  ).toBeVisible({ timeout: 20_000 })
  await dialog.getByRole("button", { name: "Compartir", exact: true }).click()
  const shared = (
    await page.waitForFunction(() => {
      const all = (window as unknown as { __shared: unknown[] }).__shared
      return all.length > 0 ? all[0] : null
    })
  ).jsonValue() as Promise<{
    keys: string[]
    name: string
    type: string
    bytes: number[]
  }>
  const { keys, name, type, bytes } = await shared
  // Sin title ni text: en iOS, con título, Instagram no ofrece Historias.
  expect(keys).toEqual(["files"])
  expect(type).toBe("image/png")
  expect(name).toMatch(
    /^resultado-rus-bal-historia\.png$|^resultado-bal-rus-historia\.png$/,
  )
  expect(pngSize(Buffer.from(bytes))).toEqual(SIZES.Historia)
})
