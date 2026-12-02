import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

// El público mira sin iniciar sesión.
test.use({ storageState: { cookies: [], origins: [] } })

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

/** Un partido en juego con dos equipos de 5, y una función para cargarle jugadas. */
async function liveGame(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const headers = {
    Authorization: `Bearer ${(await login.json()).access_token}`,
  }
  const slug = `vivo-${Math.random().toString(36).substring(2, 10)}`
  const send = async (path: string, data?: unknown, method = "post") => {
    const r = await request.fetch(`${apiUrl}${path}`, { method, headers, data })
    expect(r.ok(), await r.text()).toBeTruthy()
    return r.json()
  }
  await send("/organizations/", { name: "Liga en vivo", slug })
  const season = await send(`/orgs/${slug}/seasons`, { name: "2026" })
  const category = await send(`/orgs/${slug}/categories`, {
    name: "Primera",
    gender: "male",
  })
  const tournament = await send(`/orgs/${slug}/tournaments`, {
    name: "Apertura 2026",
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  const teams = [
    (await send(`/orgs/${slug}/teams`, { name: "Locales", short_name: "LOC" }))
      .id,
    (await send(`/orgs/${slug}/teams`, { name: "Visita", short_name: "VIS" }))
      .id,
  ]
  const regs = (await send(`${t}/registrations`, { team_ids: teams })).data as {
    id: string
  }[]
  const stage = await send(`${t}/stages`, { name: "Fase regular" })
  const group = await send(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: regs.map((r) => r.id) },
  })
  await send(`${t}/groups/${group.id}/fixture/round-robin`)
  const [game] = (await send(`${t}/games`, undefined, "get")).data as {
    id: string
    home: { registration_id: string }
  }[]
  const player = await send(
    `${t}/registrations/${game.home.registration_id}/roster/new-player`,
    {
      first_name: "Juan",
      last_name: "Tirador",
      birth_date: "1995-01-01",
      document_type: "dni",
      document_number: String(
        Math.floor(10_000_000 + Math.random() * 89_999_999),
      ),
      jersey_number: 7,
    },
  )
  await send(`${t}/games/${game.id}/status`, { status: "live" })
  const play = (body: Record<string, unknown>) =>
    send(`${t}/games/${game.id}/plays`, { id: uuidv7(), ...body })
  return { slug, tournamentId: tournament.id as string, game, player, play }
}

test("En vivo: el marcador y las jugadas llegan solas, y se filtran", async ({
  page,
  request,
}) => {
  const { slug, tournamentId, game, player, play } = await liveGame(request)
  await play({ kind: "period_start", period: 1, clock_ms: 600_000 })

  // En el inicio de la organización aparece en juego.
  await page.goto(`/${slug}`)
  const live = page.getByRole("region", { name: "En vivo" })
  await expect(live).toContainText("0 a 0")
  await live.getByRole("link").click()
  await expect(page.getByText("En vivo", { exact: true })).toBeVisible()

  // Cada jugada aparece en segundos, sin recargar.
  const shot = {
    kind: "shot",
    side: "home",
    roster_entry_id: player.id,
    period: 1,
    clock_ms: 540_000,
    points: 3,
    made: true,
  }
  await play(shot)
  const heading = page.getByRole("heading", { level: 1 })
  await expect(heading).toContainText("3 a 0", { timeout: 10_000 })
  await play({ ...shot, clock_ms: 500_000, points: 2, made: false })
  await play({ kind: "timeout", side: "away", period: 1, clock_ms: 480_000 })
  await play({ kind: "period_end", period: 1, clock_ms: 0 })
  await play({ kind: "period_start", period: 2, clock_ms: 600_000 })
  await play({ ...shot, period: 2, clock_ms: 590_000, points: 2 })
  await expect(heading).toContainText("5 a 0", { timeout: 10_000 })

  // Jugada a jugada con filtros (E9.3).
  const list = page.getByRole("list", { name: "Jugadas" })
  await expect(list).toContainText("Tiempo muerto")
  await page.getByLabel("Solo tantos").check()
  await expect(list.getByRole("listitem")).toHaveCount(2)
  await expect(list).not.toContainText("Tiempo muerto")
  await page.getByLabel("Cuarto").click()
  await page.getByRole("option", { name: "1.º cuarto" }).click()
  await expect(list.getByRole("listitem")).toHaveCount(1)
  await expect(list).toContainText("Triple convertido")
  await page.getByLabel("Solo tantos").uncheck()
  await expect(list).toContainText("Doble errado")
  await expect(list).not.toContainText("Doble convertido")
  expect(tournamentId && game.id).toBeTruthy()
})
