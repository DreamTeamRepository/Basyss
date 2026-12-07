import { readFile, writeFile } from "node:fs/promises"
import path from "node:path"
import {
  type APIRequestContext,
  expect,
  type Page,
  test,
} from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

// E11.8: desde la pestaña "Líderes" del torneo público, cualquiera (sin iniciar sesión)
// genera la placa con todos los líderes o la de una sola estadística, en historia y en
// post. Los menores salen con nombre e inicial del apellido.

const apiUrl = `${process.env.VITE_API_URL}/api/v1`
// Si se define, las placas para revisar el diseño van ahí (nunca al repo).
const evidenceDir = process.env.EVIDENCE_DIR

test.use({ storageState: { cookies: [], origins: [] } })
// Cada prueba arma su liga por la API (planteles, planilla) y genera PNG grandes.
test.describe.configure({ timeout: 90_000 })
const loading = { timeout: 15_000 }

type Game = {
  id: string
  home: { registration_id: string }
  away: { registration_id: string }
}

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

/** Una liga por la API: dos equipos (uno con escudo y colores), un partido con planilla
 * y un menor (Tomás Gutiérrez) que lidera los puntos. Con `sponsor`, el torneo tiene
 * sponsor (sin logo: la banda va con el nombre solo). */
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
  const slug = `lideres-${Math.random().toString(36).substring(2, 10)}`
  await send("/organizations/", { name: "Liga de los líderes", slug })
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
  const mkt = (
    await send(`/orgs/${slug}/teams`, {
      name: "Maxikiosco Tato",
      short_name: "MKT",
    })
  ).id
  // Un nombre que no entra: va la sigla.
  const rus = (
    await send(`/orgs/${slug}/teams`, {
      name: "Club Social, Cultural y Deportivo Río Uruguay Seguros de Villa María",
      short_name: "RUS",
    })
  ).id
  await send(
    `/orgs/${slug}/teams/${mkt}/brand`,
    { primary_color: "#0F766E", secondary_color: "#FACC15" },
    "patch",
  )
  const crest = await request.put(`${apiUrl}/orgs/${slug}/teams/${mkt}/crest`, {
    headers,
    multipart: {
      file: {
        name: "escudo.png",
        mimeType: "image/png",
        buffer: await drawCrest(page),
      },
    },
  })
  expect(crest.ok(), await crest.text()).toBeTruthy()
  await send(
    `/orgs/${slug}/teams/${rus}/brand`,
    { primary_color: "#C8102E", secondary_color: "#FFFFFF" },
    "patch",
  )
  const regs = (await send(`${t}/registrations`, { team_ids: [mkt, rus] }))
    .data as { id: string; team: { id: string } }[]
  const stage = await send(`${t}/stages`, { name: "Fase regular" })
  const group = await send(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: regs.map((r) => r.id) },
  })
  await send(`${t}/groups/${group.id}/fixture/round-robin`)
  const [game] = (await send(`${t}/games`, undefined, "get")).data as Game[]
  const g = `${t}/games/${game.id}`
  const mktReg = regs.find((r) => r.team.id === mkt)?.id as string
  const names: Record<string, [string, string, string][]> = {
    [mktReg]: [
      ["Tomás", "Gutiérrez", "2011-03-01"],
      ["Lucas", "Ferreyra", "1995-01-01"],
      ["Nicolás", "Barrera", "1994-06-10"],
      ["Matías", "Godoy", "1996-02-11"],
      ["Joaquín", "Paz", "1993-09-21"],
    ],
  }
  const roster: Record<string, string[]> = {}
  for (const side of [game.home, game.away]) {
    const id = side.registration_id
    roster[id] = []
    const people =
      names[id] ??
      ["Bautista Echeverría", "Facundo", "Tomás", "Rivero", "Santino"].map(
        (first, n): [string, string, string] => [
          first,
          `Visitante ${n + 1}`,
          "1995-01-01",
        ],
      )
    for (const [n, [first, last, birth]] of people.entries()) {
      const entry = await send(`${t}/registrations/${id}/roster/new-player`, {
        first_name: first,
        last_name: last,
        birth_date: birth,
        document_type: "dni",
        document_number: String(
          Math.floor(10_000_000 + Math.random() * 89_999_999),
        ),
        jersey_number: n + 4,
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
  // Los puntos: todos en dobles y libres, para que la planilla sume el resultado.
  const points: Record<string, number[]> = {
    [mktReg]: [31, 14, 12, 10, 7],
  }
  const other = mktReg === game.home.registration_id ? game.away : game.home
  points[other.registration_id] = [22, 18, 12, 9, 7]
  const total = (id: string) => points[id].reduce((a, b) => a + b, 0)
  await send(
    `${g}/result`,
    {
      home_score: total(game.home.registration_id),
      away_score: total(game.away.registration_id),
    },
    "put",
  )
  for (const id of [game.home.registration_id, game.away.registration_id]) {
    const isMkt = id === mktReg
    await send(
      `${g}/box-score/${id}`,
      {
        lines: roster[id].map((rosterId, n) => ({
          roster_entry_id: rosterId,
          two_made: Math.floor(points[id][n] / 2),
          two_attempted: Math.floor(points[id][n] / 2) + 3,
          free_made: points[id][n] % 2,
          free_attempted: points[id][n] % 2,
          defensive_rebounds: isMkt ? [4, 11, 6, 3, 2][n] : [9, 5, 13, 2, 1][n],
          assists: isMkt ? [3, 2, 8, 1, 4][n] : [2, 6, 1, 3, 0][n],
          steals: isMkt ? [1, 0, 2, 4, 0][n] : [0, 1, 0, 3, 1][n],
          blocks: isMkt ? [0, 2, 0, 0, 1][n] : [0, 0, 3, 0, 1][n],
        })),
      },
      "put",
    )
  }
  await send(`${g}/status`, { status: "final" })
  return `/${slug}/torneos/${tournament.id}`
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

/** Abre el diálogo (si no está abierto), elige el formato y descarga la placa. */
async function downloadPlaca(
  page: Page,
  { button, dialog: title }: { button: string; dialog: string },
  format: keyof typeof SIZES,
  name: string,
) {
  const dialog = page.getByRole("dialog", { name: title })
  if (!(await dialog.isVisible())) {
    await page.getByRole("button", { name: button }).click()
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
    new RegExp(`^lideres-.*${format.toLowerCase()}\\.png$`),
  )
  const body = await readFile(await file.path())
  expect(pngSize(body)).toEqual(SIZES[format])
  await test.info().attach(name, { body, contentType: "image/png" })
  if (evidenceDir) await writeFile(path.join(evidenceDir, name), body)
  return preview
}

const ALL = {
  button: "Compartir placa de los líderes",
  dialog: "Placa de los líderes",
}
const POINTS = {
  button: "Compartir placa de líderes en puntos",
  dialog: "Placa de líderes en Puntos",
}

test("Placa con todos los líderes, con un menor con nombre e inicial", async ({
  page,
  request,
}) => {
  const url = await createLeague(page, request, { sponsor: true })
  await page.goto(url)
  await page.getByRole("tab", { name: "Líderes" }).click()
  await expect(
    page.getByRole("region", { name: "Líderes en Puntos" }),
  ).toContainText("Tomás G.", loading)
  // La pestaña con los botones, para revisar el diseño.
  const tab = await page.screenshot({ fullPage: true })
  await test
    .info()
    .attach("pestana.png", { body: tab, contentType: "image/png" })
  if (evidenceDir) await writeFile(path.join(evidenceDir, "pestana.png"), tab)

  const preview = await downloadPlaca(
    page,
    ALL,
    "Historia",
    "lideres-todos-historia.png",
  )
  // El líder de cada estadística, con su promedio; el menor, con la inicial.
  await expect(preview).toHaveAccessibleName(
    /Puntos: Tomás G\. \(Maxikiosco Tato\), 31,0/,
  )
  await expect(preview).toHaveAccessibleName(/Rebotes: .*13,0/)
  await expect(preview).toHaveAccessibleName(/Valoración: /)
  await expect(preview).not.toHaveAccessibleName(/Gutiérrez/)
  await expect(
    page.getByRole("dialog").getByText(/No pudimos cargar/),
  ).toHaveCount(0)
  await downloadPlaca(page, ALL, "Post", "lideres-todos-post.png")
  await expect(page.getByText("Gutiérrez")).toHaveCount(0)
})

test("Placa de una sola estadística: el top 5 de puntos", async ({
  page,
  request,
}) => {
  const url = await createLeague(page, request, { sponsor: false })
  await page.goto(url)
  await page.getByRole("tab", { name: "Líderes" }).click()
  await expect(
    page.getByRole("region", { name: "Líderes en Puntos" }),
  ).toContainText("Tomás G.", loading)

  const preview = await downloadPlaca(
    page,
    POINTS,
    "Historia",
    "lideres-puntos-historia.png",
  )
  await expect(preview).toHaveAccessibleName(
    /1\. Tomás G\. \(Maxikiosco Tato\), 31,0\. 2\. .*22,0\. .*5\. /,
  )
  await expect(preview).not.toHaveAccessibleName(/Gutiérrez/)
  await downloadPlaca(page, POINTS, "Post", "lideres-puntos-post.png")

  // Otra estadística: la placa de rebotes, en historia.
  await page.keyboard.press("Escape")
  await downloadPlaca(
    page,
    {
      button: "Compartir placa de líderes en rebotes",
      dialog: "Placa de líderes en Rebotes",
    },
    "Historia",
    "lideres-rebotes-historia.png",
  )
})
