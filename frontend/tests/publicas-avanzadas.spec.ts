import { expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

test.use({ storageState: { cookies: [], origins: [] } })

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

test("Estadísticas avanzadas y mapa de tiros del equipo (E10.2 y E10.6)", async ({
  page,
  request,
}) => {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const headers = {
    Authorization: `Bearer ${(await login.json()).access_token}`,
  }
  const send = async (path: string, data?: unknown, method = "post") => {
    const r = await request.fetch(`${apiUrl}${path}`, {
      method,
      headers,
      data,
    })
    expect(r.ok(), await r.text()).toBeTruthy()
    return r.json()
  }
  const slug = `avanzadas-${Math.random().toString(36).substring(2, 10)}`
  await send("/organizations/", { name: "Liga avanzada", slug })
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
  const teamIds = [
    (await send(`/orgs/${slug}/teams`, { name: "Locales", short_name: "LOC" }))
      .id,
    (await send(`/orgs/${slug}/teams`, { name: "Visita", short_name: "VIS" }))
      .id,
  ]
  const regs = (await send(`${t}/registrations`, { team_ids: teamIds }))
    .data as { id: string }[]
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
    away: { registration_id: string }
  }[]
  const roster: Record<string, string[]> = {}
  for (const reg of [game.home.registration_id, game.away.registration_id]) {
    roster[reg] = []
    for (let n = 1; n <= 5; n++) {
      const entry = await send(`${t}/registrations/${reg}/roster/new-player`, {
        first_name: "Jugador",
        last_name: `N${n}`,
        birth_date: "1995-01-01",
        document_type: "dni",
        document_number: String(
          Math.floor(10_000_000 + Math.random() * 89_999_999),
        ),
        jersey_number: n,
      })
      roster[reg].push(entry.id)
    }
  }
  const g = `${t}/games/${game.id}`
  await send(`${g}/status`, { status: "live" })
  const play = (body: Record<string, unknown>) =>
    send(`${g}/plays`, { id: uuidv7(), period: 1, ...body })
  await play({ kind: "period_start", clock_ms: 600_000 })
  await play({
    kind: "starters",
    side: "home",
    clock_ms: 600_000,
    starters: roster[game.home.registration_id],
  })
  await play({
    kind: "starters",
    side: "away",
    clock_ms: 600_000,
    starters: roster[game.away.registration_id],
  })
  await play({
    kind: "shot",
    side: "home",
    roster_entry_id: roster[game.home.registration_id][0],
    clock_ms: 500_000,
    points: 3,
    made: true,
    x: 0.2,
    y: 0.3,
  })
  // Un tiro sin posición: cuenta, pero no rompe el mapa.
  await play({
    kind: "shot",
    side: "home",
    roster_entry_id: roster[game.home.registration_id][1],
    clock_ms: 400_000,
    points: 2,
    made: false,
  })

  await page.goto(
    `/${slug}/torneos/${tournament.id}/equipos/${game.home.registration_id}`,
  )
  const advanced = page.getByRole("region", { name: "Estadísticas avanzadas" })
  await expect(advanced).toContainText("2 posesiones")
  await expect(advanced).toContainText("150 puntos cada 100 posesiones")
  await expect(advanced.getByRole("list", { name: "Quintetos" })).toContainText(
    "+3",
  )
  const map = page.getByRole("region", { name: "Mapa de tiros de Locales" })
  await expect(map).toContainText("1 de 1 convertidos")
  await expect(map.getByRole("img")).toHaveAccessibleName("1 tiros")

  // El rival tampoco tiene partido terminado, pero sí jugada a jugada: sin tiros, sin mapa.
  await page.goto(
    `/${slug}/torneos/${tournament.id}/equipos/${game.away.registration_id}`,
  )
  await expect(
    page.getByRole("region", { name: "Estadísticas avanzadas" }),
  ).toBeVisible()
  await expect(
    page.getByRole("region", { name: /^Mapa de tiros/ }),
  ).toHaveCount(0)
})
