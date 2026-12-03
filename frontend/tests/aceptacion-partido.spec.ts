import {
  type APIRequestContext,
  type Browser,
  expect,
  type Page,
  test,
} from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"
import { waitForEmailHtml } from "./utils/mailpit"
import { randomEmail, randomPassword } from "./utils/random"

// E7.6: aceptación de punta a punta, como un partido real de la liga. El administrador
// invita al delegado por email, el delegado carga su plantel, el planillero acepta su
// invitación y carga un cuarto en la mesa (tablet) con el wifi cortado a la mitad,
// mientras el público lo sigue en vivo desde el celular. Al cerrar, cuenta en la tabla.

const apiUrl = `${process.env.VITE_API_URL}/api/v1`
const TABLET = { width: 1024, height: 768 }
const PHONE = { width: 390, height: 844 }

/** UUIDv7 con la hora de ahora, como los que genera la mesa. */
function uuidv7(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(16))
  let ms = Date.now()
  for (let i = 5; i >= 0; i--) {
    bytes[i] = ms % 256
    ms = Math.floor(ms / 256)
  }
  bytes[6] = (bytes[6] & 0x0f) | 0x70
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("")
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

const newDni = () => String(Math.floor(10_000_000 + Math.random() * 89_999_999))

async function league(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const headers = {
    Authorization: `Bearer ${(await login.json()).access_token}`,
  }
  const call = async (method: string, path: string, data?: unknown) => {
    const r = await request.fetch(`${apiUrl}${path}`, { method, headers, data })
    expect(r.ok(), await r.text()).toBeTruthy()
    return r.json()
  }
  const slug = `aceptacion-${Math.random().toString(36).substring(2, 10)}`
  await call("post", "/organizations/", { name: "Liga de aceptación", slug })
  const season = await call("post", `/orgs/${slug}/seasons`, { name: "2026" })
  const category = await call("post", `/orgs/${slug}/categories`, {
    name: "Masters",
    gender: "male",
  })
  const tournament = await call("post", `/orgs/${slug}/tournaments`, {
    name: "Clausura 2026",
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  const teamIds = []
  for (const [name, short_name] of [
    ["Maxikiosco Tato", "MKT"],
    ["Tiro y Gimnasia", "TYG"],
  ]) {
    teamIds.push(
      (await call("post", `/orgs/${slug}/teams`, { name, short_name })).id,
    )
  }
  const regs = (await call("post", `${t}/registrations`, { team_ids: teamIds }))
    .data as { id: string; team: { name: string } }[]
  const reg = (name: string) =>
    regs.find((r) => r.team.name === name)?.id as string
  // El rival ya tiene su plantel (lo cargó su delegado antes).
  for (let n = 1; n <= 6; n++) {
    await call(
      "post",
      `${t}/registrations/${reg("Tiro y Gimnasia")}/roster/new-player`,
      {
        first_name: "Rival",
        last_name: `Número${n}`,
        birth_date: "1985-01-01",
        document_type: "dni",
        document_number: newDni(),
        jersey_number: n,
      },
    )
  }
  const stage = await call("post", `${t}/stages`, { name: "Fase regular" })
  const group = await call("post", `${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: regs.map((r) => r.id) },
  })
  await call("post", `${t}/groups/${group.id}/fixture/round-robin`)
  const [game] = (await call("get", `${t}/games`)).data as {
    id: string
    home: { label: string }
  }[]
  return { slug, tournamentId: tournament.id as string, t, call, game, group }
}

const tokenOf = (html: string) => html.match(/invitacion\?token=([^"&]+)/)?.[1]

async function invitationToken(request: APIRequestContext, email: string) {
  let token: string | undefined
  await expect(async () => {
    token = tokenOf(await waitForEmailHtml({ request, query: `to:${email}` }))
    expect(token).toBeDefined()
  }).toPass({ timeout: 10_000 })
  return token as string
}

/** Acepta la invitación del email en un navegador nuevo y queda logueado. */
async function accept(
  browser: Browser,
  request: APIRequestContext,
  email: string,
  name: string,
  viewport = PHONE,
): Promise<Page> {
  const token = await invitationToken(request, email)
  const context = await browser.newContext({
    storageState: { cookies: [], origins: [] },
    viewport,
  })
  const page = await context.newPage()
  await page.goto(`/invitacion?token=${token}`)
  const password = randomPassword()
  await page.getByLabel("Nombre y apellido").fill(name)
  await page.getByLabel("Contraseña", { exact: true }).fill(password)
  await page.getByLabel("Repetí la contraseña").fill(password)
  await page.getByRole("button", { name: "Aceptar invitación" }).click()
  await page.waitForURL(/\/admin$/)
  return page
}

test("Aceptación (E7.6): de la invitación del delegado al partido cerrado en la tabla", async ({
  page,
  request,
  browser,
}) => {
  test.setTimeout(180_000)
  const { slug, tournamentId, t, call, game, group } = await league(request)

  // 1. El administrador invita al delegado desde Equipos; le llega por email.
  const delegateEmail = randomEmail()
  await page.goto(`/${slug}/admin/equipos`)
  await page
    .getByRole("row")
    .filter({ hasText: "Maxikiosco Tato" })
    .getByRole("button", { name: "Delegados de Maxikiosco Tato" })
    .click()
  const teamDialog = page.getByRole("dialog")
  await teamDialog.getByLabel("Email del delegado").fill(delegateEmail)
  await teamDialog.getByRole("button", { name: "Invitar", exact: true }).click()
  await expect(
    page.getByText(`Le enviamos la invitación a ${delegateEmail}`),
  ).toBeVisible()

  // 2. El delegado acepta desde el celular y carga a sus seis jugadores.
  const delegate = await accept(
    browser,
    request,
    delegateEmail,
    "Lucía Delegada",
  )
  await delegate
    .getByRole("link", { name: "Plantel de Maxikiosco Tato en Clausura 2026" })
    .click()
  const rosterDialog = delegate.getByRole("dialog")
  for (let n = 1; n <= 6; n++) {
    await delegate
      .getByRole("button", { name: "Dar de alta jugadores" })
      .click()
    await rosterDialog.getByLabel("Nombre").fill("Tato")
    await rosterDialog.getByLabel("Apellido").fill(`Jugador${n}`)
    await rosterDialog.getByLabel("Fecha de nacimiento").fill("1980-05-10")
    await rosterDialog.getByLabel("Número de documento").fill(newDni())
    await rosterDialog.getByLabel("Camiseta").fill(String(n))
    await rosterDialog
      .getByRole("button", { name: "Cargar y dar de alta" })
      .click()
    await expect(
      delegate.getByText(`Diste de alta a Tato Jugador${n} en Maxikiosco Tato`),
    ).toBeVisible()
  }
  await expect(delegate.getByText("6 jugadores activos")).toBeVisible()
  await delegate.context().close()

  // 3. El planillero acepta su invitación y el administrador le asigna el partido.
  const scorekeeperEmail = randomEmail()
  await call("post", `/orgs/${slug}/invitations`, {
    email: scorekeeperEmail,
    role: "scorekeeper",
  })
  const mesa = await accept(
    browser,
    request,
    scorekeeperEmail,
    "Ana Planillera",
    TABLET,
  )
  const members = (await call("get", `/orgs/${slug}/members`)).data as {
    user_id: string
    email: string
  }[]
  const scorekeeper = members.find((m) => m.email === scorekeeperEmail)
  await call("patch", `${t}/games/${game.id}`, {
    scorekeeper_user_id: scorekeeper?.user_id,
  })
  await call("post", `${t}/games/${game.id}/status`, { status: "live" })

  // 4. El público abre el partido en el celular, sin cuenta.
  const fan = await (
    await browser.newContext({
      storageState: { cookies: [], origins: [] },
      viewport: PHONE,
    })
  ).newPage()
  await fan.goto(`/${slug}/torneos/${tournamentId}/partidos/${game.id}`)
  await expect(fan.getByText("En vivo", { exact: true })).toBeVisible()

  // 5. En la mesa: desde "Tus partidos" a la mesa, la carga, los titulares y el cuarto.
  await mesa.reload()
  await mesa
    .getByRole("link", { name: /^Mesa de / })
    .first()
    .click()
  await mesa.getByRole("button", { name: "Tomar la carga" }).click()
  const home = game.home.label === "Maxikiosco Tato" ? "Jugador" : "Número"
  const away = home === "Jugador" ? "Número" : "Jugador"
  for (const [team, last] of [
    [game.home.label, home],
    [
      game.home.label === "Maxikiosco Tato"
        ? "Tiro y Gimnasia"
        : "Maxikiosco Tato",
      away,
    ],
  ]) {
    const region = mesa.getByRole("region", { name: team })
    for (let n = 1; n <= 5; n++) {
      await region.getByRole("button", { name: `${n} ${last}${n}` }).click()
    }
    await region.getByRole("button", { name: "Cargar titulares" }).click()
    await expect(
      region.getByRole("button", { name: `2 ✓ 1 ${last}1` }),
    ).toBeVisible()
  }
  await mesa.getByRole("button", { name: "Empezar período" }).click()
  await mesa.getByRole("button", { name: "Arrancar" }).click()
  const linked = mesa.getByRole("region", { name: "Jugada vinculada" })
  const sync = mesa.getByRole("status", { name: "Sincronización" })

  // Un doble con asistencia: el público lo ve en segundos.
  await mesa.getByRole("button", { name: `2 ✓ 1 ${home}1` }).click()
  await linked.getByRole("button", { name: `2 ${home}2` }).click()
  const score = fan.getByRole("heading", { level: 1 })
  await expect(score).toContainText("2 a 0", { timeout: 15_000 })
  await expect(sync).toContainText("todo sincronizado")

  // Se corta el wifi de la mesa: sigue cargando, con su reloj.
  await mesa.context().setOffline(true)
  await mesa.getByRole("button", { name: `3 ✓ 3 ${away}3` }).click()
  await linked.getByRole("button", { name: "Sin asistencia" }).click()
  await mesa.getByRole("button", { name: `Falta 4 ${away}4` }).click()
  await mesa.getByRole("button", { name: `TL ✓ 1 ${home}1` }).click()
  await mesa.getByRole("button", { name: `TL ✗ 1 ${home}1` }).click()
  await linked.getByRole("button", { name: `5 ${away}5` }).click()
  await mesa.getByRole("button", { name: `Cambio 5 ${home}5` }).click()
  await linked.getByRole("button", { name: `6 ${home}6` }).click()
  await expect(sync).toContainText("Sin conexión")
  await expect(sync).toContainText("6 jugadas sin sincronizar")
  // El público todavía no las ve.
  await expect(score).toContainText("2 a 0")

  // Vuelve el wifi: llega todo una sola vez y el público se pone al día.
  await mesa.context().setOffline(false)
  await expect(sync).toContainText("todo sincronizado", { timeout: 20_000 })
  await expect(score).toContainText("3 a 3", { timeout: 15_000 })
  await mesa.getByRole("button", { name: "Frenar" }).click()
  await mesa.getByRole("button", { name: "Terminar período" }).click()

  const plays = await call("get", `${t}/games/${game.id}/plays`)
  const ids = plays.data.map((p: { id: string }) => p.id)
  expect(new Set(ids).size).toBe(ids.length)
  expect([plays.home_score, plays.away_score]).toEqual([3, 3])
  // El rebote del libre errado quedó vinculado y la planilla sale de las jugadas.
  const stats = await call("get", `${t}/games/${game.id}/play-stats`)
  expect(stats.home.points).toBe(3)
  await fan
    .getByRole("region", { name: "Jugada a jugada" })
    .getByLabel("Solo tantos")
    .check()
  await expect(
    fan.getByRole("list", { name: "Jugadas" }).getByRole("listitem"),
  ).toHaveCount(3)

  // 6. El resto del partido (un doble del local en el cuarto) y el administrador lo
  // termina y lo cierra: el resultado sale de las jugadas y cuenta en la tabla pública.
  const homeSide = (await call("get", `${t}/games/${game.id}/plays`)).data.find(
    (p: { kind: string; side: string; roster_entry_id: string }) =>
      p.kind === "shot" && p.side === "home",
  )
  await call("post", `${t}/games/${game.id}/plays`, {
    id: uuidv7(),
    kind: "shot",
    side: "home",
    roster_entry_id: homeSide.roster_entry_id,
    period: 4,
    clock_ms: 10_000,
    points: 2,
    made: true,
  })
  const final = await call("post", `${t}/games/${game.id}/status`, {
    status: "final",
  })
  expect([final.home_score, final.away_score]).toEqual([5, 3])
  await call("post", `${t}/games/${game.id}/status`, { status: "closed" })
  const standings = await call(
    "get",
    `/public/orgs/${slug}/tournaments/${tournamentId}/groups/${group.id}/standings`,
  )
  expect(
    standings.rows.reduce(
      (sum: number, r: { played: number }) => sum + r.played,
      0,
    ),
  ).toBe(2)
})
