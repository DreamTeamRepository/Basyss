import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

// La mesa es para tablet.
test.use({ viewport: { width: 1024, height: 768 } })

/** Un partido en juego entre dos equipos de 7 jugadores, por la API. */
async function createGame(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const slug = `mesa-${Math.random().toString(36).substring(2, 10)}`
  const send = async (path: string, data?: unknown, method = "post") => {
    const response = await request.fetch(`${apiUrl}${path}`, {
      method,
      headers,
      data,
    })
    expect(response.ok(), await response.text()).toBeTruthy()
    return response.json()
  }
  await send("/organizations/", { name: "Liga de la mesa", slug })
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
  const registrations = (
    await send(`${t}/registrations`, { team_ids: teamIds })
  ).data as { id: string; team: { short_name: string } }[]
  for (const registration of registrations) {
    const short = registration.team.short_name
    for (let n = 1; n <= 7; n++) {
      await send(`${t}/registrations/${registration.id}/roster/new-player`, {
        first_name: "Jugador",
        last_name: `${short}${n}`,
        birth_date: "1995-01-01",
        document_type: "dni",
        document_number: String(
          Math.floor(10_000_000 + Math.random() * 89_999_999),
        ),
        jersey_number: n,
      })
    }
  }
  const stage = await send(`${t}/stages`, { name: "Fase regular" })
  const group = await send(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: registrations.map((r) => r.id) },
  })
  await send(`${t}/groups/${group.id}/fixture/round-robin`)
  const [game] = (await send(`${t}/games`, undefined, "get")).data as {
    id: string
    home: { label: string }
  }[]
  await send(`${t}/games/${game.id}/status`, { status: "live" })
  return { slug, tournamentId: tournament.id as string, game, t, send }
}

test("Cargar un cuarto en la mesa: titulares, tiros, rebote, falta y libres, cambio y anulación", async ({
  page,
  request,
}) => {
  const { slug, tournamentId, game, t, send } = await createGame(request)
  await page.goto(`/mesa/${slug}/${tournamentId}/${game.id}`)
  await page.getByRole("button", { name: "Tomar la carga" }).click()
  await expect(page.getByRole("button", { name: "Arrancar" })).toBeVisible()

  // El local juega de local: sus jugadores son LOC o VIS según el sorteo del fixture.
  const homeShort = game.home.label === "Locales" ? "LOC" : "VIS"
  const awayShort = homeShort === "LOC" ? "VIS" : "LOC"
  for (const short of [homeShort, awayShort]) {
    const team = page.getByRole("region", {
      name: short === "LOC" ? "Locales" : "Visita",
    })
    for (let n = 1; n <= 5; n++) {
      await team.getByRole("button", { name: `${n} ${short}${n}` }).click()
    }
    await team.getByRole("button", { name: "Cargar titulares" }).click()
    await expect(
      team.getByRole("button", { name: `2 ✓ 1 ${short}1` }),
    ).toBeVisible()
  }
  await page.getByRole("button", { name: "Empezar período" }).click()
  await page.getByRole("button", { name: "Arrancar" }).click()
  await expect(page.getByRole("button", { name: "Frenar" })).toBeVisible()

  // Doble del 1 local con asistencia del 2.
  await page.getByRole("button", { name: `2 ✓ 1 ${homeShort}1` }).click()
  const linked = page.getByRole("region", { name: "Jugada vinculada" })
  await linked.getByRole("button", { name: `2 ${homeShort}2` }).click()
  await expect(linked).toBeHidden()
  // Triple errado del visitante, rebote defensivo del 3 local.
  await page.getByRole("button", { name: `3 ✗ 1 ${awayShort}1` }).click()
  await linked.getByRole("button", { name: `3 ${homeShort}3` }).click()
  await expect(linked).toBeHidden()
  // Falta del 2 visitante y un libre convertido del 1 local.
  await page.getByRole("button", { name: `Falta 2 ${awayShort}2` }).click()
  await page.getByRole("button", { name: `TL ✓ 1 ${homeShort}1` }).click()
  // Cambio: sale el 5 local, entra el 6.
  await page.getByRole("button", { name: `Cambio 5 ${homeShort}5` }).click()
  await linked.getByRole("button", { name: `6 ${homeShort}6` }).click()
  await expect(
    page.getByRole("button", { name: `2 ✓ 6 ${homeShort}6` }),
  ).toBeVisible()
  // Un doble mal cargado del visitante, que se anula.
  await page.getByRole("button", { name: `2 ✓ 3 ${awayShort}3` }).click()
  await linked.getByRole("button", { name: "Sin asistencia" }).click()
  await page
    .getByRole("region", { name: "Últimas jugadas" })
    .getByRole("button", { name: "Anular" })
    .first()
    .click()

  await page.getByRole("button", { name: "Frenar" }).click()
  await page.getByRole("button", { name: "Terminar período" }).click()

  // El servidor tiene el cuarto: 3 a 0 y las estadísticas que salen de las jugadas.
  await expect(async () => {
    const plays = await send(`${t}/games/${game.id}/plays`, undefined, "get")
    expect([plays.home_score, plays.away_score]).toEqual([3, 0])
  }).toPass()
  const stats = await send(`${t}/games/${game.id}/play-stats`, undefined, "get")
  expect(stats.home.points).toBe(3)
  await expect(page.getByRole("region", { name: "Marcador" })).toContainText(
    "3",
  )
})
