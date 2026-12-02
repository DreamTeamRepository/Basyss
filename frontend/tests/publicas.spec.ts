import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

// Las páginas públicas se ven sin iniciar sesión.
test.use({ storageState: { cookies: [], origins: [] } })

/** Un torneo de 4 equipos con la fase regular generada y un resultado cargado. */
async function createLeague(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const slug = `publica-${Math.random().toString(36).substring(2, 10)}`
  const send = async (method: "post" | "put", path: string, data?: unknown) => {
    const response = await request[method](`${apiUrl}${path}`, {
      headers,
      data,
    })
    expect(response.ok(), await response.text()).toBeTruthy()
    return response.json()
  }
  await send("post", "/organizations/", { name: "Liga Pública", slug })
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
  const teamIds: string[] = []
  for (const [name, short] of [
    ["Maxikiosco Tato", "MKT"],
    ["Tiro y Gimnasia", "TyG"],
    ["Río Uruguay Seguros", "RUS"],
    ["Aberturas Martoglio", "AM"],
  ]) {
    teamIds.push(
      (await send("post", `/orgs/${slug}/teams`, { name, short_name: short }))
        .id,
    )
  }
  const registrations = (
    await send("post", `${t}/registrations`, { team_ids: teamIds })
  ).data as { id: string }[]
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
  const game = fixture.rounds[0].games[0]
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
  return { slug, game: `${game.home.label} vs. ${game.away.label}` }
}

test("Las páginas públicas: inicio, fixture, tabla y partido", async ({
  page,
  request,
}) => {
  const { slug, game } = await createLeague(request)

  // Inicio: los torneos de la organización.
  await page.goto(`/${slug}`)
  await expect(page.getByRole("link", { name: "Liga Pública" })).toBeVisible()
  await page.getByRole("link", { name: /Apertura 2026/ }).click()

  // Fixture con el resultado.
  await expect(
    page.getByRole("heading", { name: "Apertura 2026", level: 1 }),
  ).toBeVisible()
  const row = page.getByRole("listitem", { name: game })
  await expect(row).toContainText("70 a 61")

  // Tabla de posiciones.
  await page.getByRole("tab", { name: "Posiciones" }).click()
  const table = page.getByRole("region", { name: "Tabla de Fase regular" })
  await expect(table.getByRole("row")).toHaveCount(5)

  // Página del partido, con los parciales.
  await page.getByRole("tab", { name: "Partidos" }).click()
  await row.getByRole("link").click()
  await expect(page.getByRole("heading", { level: 1 })).toContainText("70 a 61")
  await expect(page.getByRole("region", { name: "Parciales" })).toBeVisible()

  // Una organización que no existe.
  await page.goto("/no-existe-esta-liga")
  await expect(
    page.getByRole("heading", { name: "No encontramos esta organización" }),
  ).toBeVisible()
})
