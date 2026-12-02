import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

/** Un torneo de 2 equipos con 6 jugadores cada uno y la fase regular generada. */
async function createLeague(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const slug = `planilla-${Math.random().toString(36).substring(2, 10)}`
  const post = async (path: string, data?: unknown) => {
    const response = await request.post(`${apiUrl}${path}`, { headers, data })
    expect(response.ok(), await response.text()).toBeTruthy()
    return response.json()
  }
  await post("/organizations/", { name: "Liga de planillas", slug })
  const season = await post(`/orgs/${slug}/seasons`, { name: "2026" })
  const category = await post(`/orgs/${slug}/categories`, {
    name: "Primera",
    gender: "male",
  })
  const tournament = await post(`/orgs/${slug}/tournaments`, {
    name: "Apertura 2026",
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  const teamIds = [
    (await post(`/orgs/${slug}/teams`, { name: "Locales", short_name: "LOC" }))
      .id,
    (await post(`/orgs/${slug}/teams`, { name: "Visita", short_name: "VIS" }))
      .id,
  ]
  const registrations = (
    await post(`${t}/registrations`, { team_ids: teamIds })
  ).data as { id: string }[]
  for (const [index, registration] of registrations.entries()) {
    for (let n = 1; n <= 6; n++) {
      await post(`${t}/registrations/${registration.id}/roster/new-player`, {
        first_name: `Jugador ${n}`,
        last_name: `Equipo${index + 1}`,
        birth_date: "1995-01-01",
        document_type: "dni",
        document_number: String(
          Math.floor(10_000_000 + Math.random() * 89_999_999),
        ),
        jersey_number: n,
      })
    }
  }
  const stage = await post(`${t}/stages`, { name: "Fase regular" })
  const group = await post(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: registrations.map((r) => r.id) },
  })
  await post(`${t}/groups/${group.id}/fixture/round-robin`)
  // Con dos equipos hay un solo partido: se pone en juego para cargar los totales.
  const games = await request.get(`${apiUrl}${t}/games`, { headers })
  const [game] = (await games.json()).data as { id: string }[]
  await post(`${t}/games/${game.id}/status`, { status: "live" })
  return { slug, tournamentId: tournament.id as string }
}

test("Cargar la alineación y la planilla de un equipo", async ({
  page,
  request,
}) => {
  const { slug, tournamentId } = await createLeague(request)
  await page.goto(`/${slug}/admin/torneos/${tournamentId}/fixture`)
  const game = page
    .getByRole("list", { name: "Partidos de la Fecha 1" })
    .getByRole("listitem")
    .first()
  const label = await game.getAttribute("aria-label")
  await page.getByRole("button", { name: `Planilla de ${label}` }).click()
  const dialog = page.getByRole("dialog")
  await expect(dialog.getByRole("heading", { name: "Planilla" })).toBeVisible()

  // Cinco titulares, el primero capitán, y uno más en el banco.
  const home = (await dialog.getByRole("tab").first().textContent()) ?? ""
  const team = home === "Locales" ? "Equipo1" : "Equipo2"
  for (let n = 1; n <= 6; n++) {
    const name = `${n} Jugador ${n} ${team}`
    await dialog.getByLabel(`En la alineación: ${name}`).check()
    if (n <= 5) await dialog.getByLabel(`Titular: ${name}`).check()
  }
  await dialog.getByLabel(`Capitán: 1 Jugador 1 ${team}`).check()
  await expect(dialog).toContainText("Alineación · 6 de 12 · 5 de 5 titulares")
  await dialog.getByRole("button", { name: "Guardar alineación" }).click()
  await expect(page.getByText("Guardaste la alineación")).toBeVisible()

  // Los totales: el 1 metió tres dobles y un triple.
  await dialog.getByLabel(`2 conv., 1 ${team}`).fill("3")
  await dialog.getByLabel(`2 int., 1 ${team}`).fill("5")
  await dialog.getByLabel(`3 conv., 1 ${team}`).fill("1")
  await dialog.getByLabel(`3 int., 1 ${team}`).fill("2")
  await dialog.getByRole("button", { name: "Guardar planilla" }).click()
  await expect(
    dialog.getByRole("heading", { name: /Totales · 9 puntos/ }),
  ).toBeVisible()
})
