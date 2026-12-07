import { writeFile } from "node:fs/promises"
import path from "node:path"
import {
  type APIRequestContext,
  expect,
  type Locator,
  type Page,
  test,
} from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"
import { waitForEmailHtml } from "./utils/mailpit"
import { randomEmail, randomPassword } from "./utils/random"
import { logInUser } from "./utils/user"

// E11.2: el administrador y el delegado del equipo cargan los colores y el escudo, y se
// ven en las páginas públicas (equipo, fixture, tabla y partido).

const apiUrl = `${process.env.VITE_API_URL}/api/v1`
// Si se define, las capturas para revisar el diseño van ahí (nunca al repo).
const evidenceDir = process.env.EVIDENCE_DIR

/** Un torneo con tres equipos, la fase regular, un resultado y una delegada de
 * Maxikiosco Tato, todo por la API. */
async function createLeague(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const send = async (method: "post" | "put", url: string, data?: unknown) => {
    const response = await request[method](`${apiUrl}${url}`, {
      headers,
      data,
    })
    expect(response.ok(), await response.text()).toBeTruthy()
    return response.json()
  }
  const slug = `escudo-${Math.random().toString(36).substring(2, 10)}`
  await send("post", "/organizations/", { name: "Liga de escudos", slug })
  const season = await send("post", `/orgs/${slug}/seasons`, { name: "2026" })
  const category = await send("post", `/orgs/${slug}/categories`, {
    name: "Primera",
    gender: "male",
  })
  const tournament = await send("post", `/orgs/${slug}/tournaments`, {
    name: "Apertura 2026",
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  const teams: Record<string, string> = {}
  for (const [name, short] of [
    ["Maxikiosco Tato", "MKT"],
    ["Balcap", "BAL"],
    ["Tiro y Gimnasia", "TyG"],
  ]) {
    teams[short] = (
      await send("post", `/orgs/${slug}/teams`, { name, short_name: short })
    ).id
  }
  const registrations = (
    await send("post", `${t}/registrations`, {
      team_ids: Object.values(teams),
    })
  ).data as { id: string; team: { id: string } }[]
  const stage = await send("post", `${t}/stages`, { name: "Fase regular" })
  const group = await send("post", `${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: registrations.map((r) => r.id) },
  })
  const fixture = await send(
    "post",
    `${t}/groups/${group.id}/fixture/round-robin`,
  )
  const games = fixture.rounds.flatMap(
    (round: { games: unknown[] }) => round.games,
  ) as {
    id: string
    home: { label: string }
    away: { label: string }
  }[]
  const game = games.find((g) =>
    [g.home.label, g.away.label].includes("Maxikiosco Tato"),
  )
  if (!game) throw new Error("Maxikiosco Tato no tiene partidos")
  await send("put", `${t}/games/${game.id}/result`, {
    home_score: 70,
    away_score: 61,
    periods: [
      [20, 15],
      [15, 16],
      [20, 15],
      [15, 15],
    ],
  })

  // La delegada de Maxikiosco Tato, invitada desde el equipo.
  const email = randomEmail()
  const password = randomPassword()
  await send("post", `/orgs/${slug}/teams/${teams.MKT}/delegate-invitations`, {
    email,
  })
  const emailHtml = await waitForEmailHtml({ request, query: `to:${email}` })
  const token = emailHtml.match(/invitacion\?token=([^"&]+)/)?.[1]
  expect(token).toBeDefined()
  const accepted = await request.post(`${apiUrl}/invitations/${token}/accept`, {
    data: { full_name: "Lucía Delegada", password },
  })
  expect(accepted.ok()).toBeTruthy()

  return {
    slug,
    tournamentId: tournament.id as string,
    tato: registrations.find((r) => r.team.id === teams.MKT)?.id as string,
    game,
    delegate: { email, password },
  }
}

/** Un PNG chico dibujado en el navegador: un círculo verde agua con borde amarillo. */
async function crestPng(page: Page) {
  const base64 = await page.evaluate(() => {
    const canvas = document.createElement("canvas")
    canvas.width = 64
    canvas.height = 64
    const context = canvas.getContext("2d")
    if (!context) throw new Error("Sin canvas")
    context.fillStyle = "#FACC15"
    context.beginPath()
    context.arc(32, 32, 31, 0, Math.PI * 2)
    context.fill()
    context.fillStyle = "#0F766E"
    context.beginPath()
    context.arc(32, 32, 25, 0, Math.PI * 2)
    context.fill()
    return canvas.toDataURL("image/png").split(",")[1]
  })
  return Buffer.from(base64, "base64")
}

/** Una captura para revisar el diseño: va al reporte de Playwright (también el del CI)
 * y, si se define EVIDENCE_DIR, a esa carpeta. */
async function capture(name: string, target: Page | Locator) {
  const body =
    "goto" in target
      ? await target.screenshot({ fullPage: true })
      : await target.screenshot()
  await test.info().attach(name, { body, contentType: "image/png" })
  if (evidenceDir) await writeFile(path.join(evidenceDir, name), body)
}

/** Que la imagen del escudo cargó (no es un ícono roto). */
async function expectLoaded(page: Page, name: string) {
  const crest = page.getByRole("img", { name, exact: true }).first()
  await expect(crest).toBeVisible()
  await expect(crest).toHaveAttribute("src", /\/media\/teams\/|^https:/)
  await expect
    .poll(() => crest.evaluate((img: HTMLImageElement) => img.naturalWidth))
    .toBeGreaterThan(0)
}

test("El administrador carga colores y escudo, y se ven en las páginas públicas", async ({
  page,
  request,
}) => {
  const { slug, tournamentId, tato, game } = await createLeague(request)

  await page.goto(`/${slug}/admin/equipos`)
  const row = page.getByRole("row").filter({ hasText: "Maxikiosco Tato" })
  // Sin escudo, la sigla sobre el color por defecto.
  await expect(row.getByRole("img", { name: "Maxikiosco Tato" })).toBeVisible()
  await row
    .getByRole("button", { name: "Escudo y colores de Maxikiosco Tato" })
    .click()

  const dialog = page.getByRole("dialog")
  await expect(
    dialog.getByRole("heading", { name: "Escudo y colores" }),
  ).toBeVisible()
  // Entra entero: sin desplazamiento horizontal en el diálogo.
  expect(
    await dialog.evaluate((el) => el.scrollWidth <= el.clientWidth),
  ).toBe(true)
  // Un color mal escrito no se guarda.
  await dialog.getByLabel("Color principal", { exact: true }).fill("verde agua")
  await dialog.getByRole("button", { name: "Guardar colores" }).click()
  await expect(
    dialog.getByText("Escribí el color como #1D4ED8 (# y seis dígitos)"),
  ).toBeVisible()
  await dialog.getByLabel("Color principal", { exact: true }).fill("#0f766e")
  await dialog.getByLabel("Color secundario", { exact: true }).fill("#FACC15")
  await expect(dialog.getByLabel("Elegir el color principal")).toHaveValue(
    "#0f766e",
  )

  // El escudo se sube enseguida, desde el mismo diálogo.
  const chooser = page.waitForEvent("filechooser")
  await dialog.getByRole("button", { name: "Subir escudo" }).click()
  await (await chooser).setFiles({
    name: "escudo.png",
    mimeType: "image/png",
    buffer: await crestPng(page),
  })
  await expect(
    page.getByText("Cargaste el escudo de Maxikiosco Tato"),
  ).toBeVisible()
  await expect(
    dialog.getByRole("button", { name: "Cambiar escudo" }),
  ).toBeVisible()
  await expect(
    dialog.getByRole("button", { name: "Sacar escudo" }),
  ).toBeVisible()
  await dialog.getByRole("button", { name: "Guardar colores" }).click()
  await expect(
    page.getByText("Guardaste los colores de Maxikiosco Tato"),
  ).toBeVisible()
  await expect(dialog).not.toBeVisible()

  // Volver a abrir muestra lo guardado, en mayúsculas.
  await row
    .getByRole("button", { name: "Escudo y colores de Maxikiosco Tato" })
    .click()
  await expect(
    dialog.getByLabel("Color principal", { exact: true }),
  ).toHaveValue("#0F766E")
  await dialog.getByRole("button", { name: "Cancelar" }).click()

  // Página pública del equipo: el escudo en la cabecera.
  const visitor = await page
    .context()
    .browser()
    ?.newContext({
      storageState: { cookies: [], origins: [] },
    })
  if (!visitor) throw new Error("Sin navegador")
  const pub = await visitor.newPage()
  await pub.goto(`/${slug}/torneos/${tournamentId}/equipos/${tato}`)
  await expect(
    pub.getByRole("heading", { name: "Maxikiosco Tato", level: 1 }),
  ).toBeVisible()
  await expectLoaded(pub, "Maxikiosco Tato")

  // El fixture: el escudo de Tato y, para su rival sin escudo, la sigla con su color.
  await pub.goto(`/${slug}/torneos/${tournamentId}`)
  const gameRow = pub.getByRole("listitem", {
    name: `${game.home.label} vs. ${game.away.label}`,
  })
  await expect(gameRow).toContainText("70 a 61")
  await expect(
    gameRow.getByRole("img", { name: "Maxikiosco Tato" }),
  ).toBeVisible()
  const rival =
    game.home.label === "Maxikiosco Tato" ? game.away.label : game.home.label
  await expect(gameRow.getByRole("img", { name: rival })).toBeVisible()

  // La tabla de posiciones, con los escudos.
  await pub.getByRole("tab", { name: "Posiciones" }).click()
  const table = pub.getByRole("region", { name: "Tabla de Fase regular" })
  await expect(
    table.getByRole("img", { name: "Maxikiosco Tato" }),
  ).toBeVisible()
  await expect(table.getByRole("img", { name: "Balcap" })).toBeVisible()
  await capture("tabla.png", table)

  // La cabecera del partido.
  await pub.getByRole("tab", { name: "Partidos" }).click()
  await gameRow.getByRole("link").click()
  await expect(pub.getByRole("heading", { level: 1 })).toContainText("70 a 61")
  await expectLoaded(pub, "Maxikiosco Tato")
  await expect(pub.getByRole("img", { name: rival })).toBeVisible()
  await capture("partido.png", pub)

  await pub.goto(`/${slug}/torneos/${tournamentId}`)
  await expect(gameRow).toBeVisible()
  await capture("fixture.png", pub)
  await visitor.close()
})

test("El delegado del equipo también cambia su escudo, y solo el de su equipo", async ({
  browser,
  request,
}) => {
  const { slug, tournamentId, tato, delegate } = await createLeague(request)
  const context = await browser.newContext({
    storageState: { cookies: [], origins: [] },
  })
  const page = await context.newPage()
  await logInUser(page, delegate.email, delegate.password)

  // Desde el inicio de la organización, en "Tus equipos".
  await page.goto(`/${slug}/admin`)
  const mine = page.getByRole("region", { name: "Tus equipos" })
  await mine
    .getByRole("button", { name: "Escudo y colores de Maxikiosco Tato" })
    .click()
  const dialog = page.getByRole("dialog")
  await dialog.getByLabel("Color principal", { exact: true }).fill("#7E22CE")
  await dialog.getByRole("button", { name: "Guardar colores" }).click()
  await expect(
    page.getByText("Guardaste los colores de Maxikiosco Tato"),
  ).toBeVisible()

  const chooser = page.waitForEvent("filechooser")
  await mine
    .getByRole("button", { name: "Escudo y colores de Maxikiosco Tato" })
    .click()
  await dialog.getByRole("button", { name: "Subir escudo" }).click()
  await (await chooser).setFiles({
    name: "escudo.png",
    mimeType: "image/png",
    buffer: await crestPng(page),
  })
  await expect(
    page.getByText("Cargaste el escudo de Maxikiosco Tato"),
  ).toBeVisible()
  await dialog.getByRole("button", { name: "Cancelar" }).click()

  // En Equipos, solo el suyo tiene el botón.
  await page.goto(`/${slug}/admin/equipos`)
  const tatoRow = page.getByRole("row").filter({ hasText: "Maxikiosco Tato" })
  await expect(
    tatoRow.getByRole("button", {
      name: "Escudo y colores de Maxikiosco Tato",
    }),
  ).toBeVisible()
  await expect(
    page.getByRole("button", { name: "Escudo y colores de Balcap" }),
  ).toHaveCount(0)
  await expect(
    page.getByRole("button", { name: "Editar el equipo Maxikiosco Tato" }),
  ).toHaveCount(0)

  // Y se ve en la página pública del equipo.
  await page.goto(`/${slug}/torneos/${tournamentId}/equipos/${tato}`)
  await expectLoaded(page, "Maxikiosco Tato")
  await context.close()
})
