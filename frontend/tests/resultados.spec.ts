import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

const TEAMS = [
  ["Maxikiosco Tato", "MKT"],
  ["Tiro y Gimnasia", "TyG"],
  ["Río Uruguay Seguros", "RUS"],
  ["Aberturas Martoglio", "AM"],
]

/** Un torneo de 4 equipos con la fase regular generada, por la API. */
async function createLeague(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const slug = `resultados-${Math.random().toString(36).substring(2, 10)}`
  const post = async (path: string, data?: unknown) => {
    const response = await request.post(`${apiUrl}${path}`, { headers, data })
    expect(response.ok(), await response.text()).toBeTruthy()
    return response.json()
  }
  await post("/organizations/", { name: "Liga de resultados", slug })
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
  const teamIds: string[] = []
  for (const [name, shortName] of TEAMS) {
    teamIds.push(
      (await post(`/orgs/${slug}/teams`, { name, short_name: shortName })).id,
    )
  }
  const registrations = (
    await post(`${t}/registrations`, { team_ids: teamIds })
  ).data as { id: string; team: { id: string } }[]
  const byTeam = new Map(registrations.map((r) => [r.team.id, r.id]))
  const stage = await post(`${t}/stages`, { name: "Fase regular" })
  const group = await post(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: teamIds.map((id) => byTeam.get(id)) },
  })
  const fixture = await post(`${t}/groups/${group.id}/fixture/round-robin`)
  return { slug, tournamentId: tournament.id as string, fixture }
}

test("Cargar el resultado, cerrar el partido y un W.O.", async ({
  page,
  request,
}) => {
  const { slug, tournamentId } = await createLeague(request)
  await page.goto(`/${slug}/admin/torneos/${tournamentId}/fixture`)
  const dialog = page.getByRole("dialog")
  const first = page
    .getByRole("list", { name: "Fechas de Fase regular" })
    .getByRole("article", { name: "Fecha 1" })
  const games = first.getByRole("list", { name: "Partidos de la Fecha 1" })
  const [game, other] = [
    games.getByRole("listitem").nth(0),
    games.getByRole("listitem").nth(1),
  ]
  const label = await game.getAttribute("aria-label")
  const otherLabel = await other.getAttribute("aria-label")

  // Resultado de un partido programado: queda finalizado.
  await first.getByRole("button", { name: `Resultado de ${label}` }).click()
  await expect(dialog.getByRole("heading")).toHaveText("Resultado")
  // En el diálogo, el nombre completo de cada equipo.
  const fullName = new Map(TEAMS.map(([name, short]) => [short, name]))
  const [home, away] = (label ?? "")
    .split(" vs. ")
    .map((short) => fullName.get(short) ?? short)
  await dialog.getByLabel(home, { exact: true }).fill("70")
  await dialog.getByLabel(away, { exact: true }).fill("61")
  await dialog.getByRole("button", { name: "Guardar resultado" }).click()
  await expect(dialog).toBeHidden()
  await expect(game).toContainText("70 a 61")
  await expect(game).toContainText("Finalizado")

  // La tabla se actualiza: el ganador arriba, con 2 puntos y +9.
  const table = page.getByRole("region", { name: "Tabla de Fase regular" })
  const firstRow = table.getByRole("row").nth(1)
  await expect(firstRow).toContainText(home)
  // Columnas: #, Equipo, PJ, PG, PP, TF, TC, Dif, Pts y Desempate.
  await expect(firstRow.getByRole("cell").nth(8)).toHaveText("2")
  await expect(firstRow).toContainText("+9")

  // El administrador lo cierra.
  await first.getByRole("button", { name: `Resultado de ${label}` }).click()
  await dialog.getByRole("button", { name: "Cerrar partido" }).click()
  await expect(dialog).toBeHidden()
  await expect(game).toContainText("Cerrado")

  // W.O.: 20 a 0 para el que se presentó.
  await first
    .getByRole("button", { name: `Resultado de ${otherLabel}` })
    .click()
  await dialog.getByRole("combobox", { name: "Cómo terminó" }).click()
  await page.getByRole("option", { name: "W.O. (20 a 0)" }).click()
  await dialog.getByRole("combobox", { name: "Perdió por W.O." }).click()
  await page.getByRole("option").first().click()
  await dialog.getByRole("button", { name: "Guardar resultado" }).click()
  await expect(dialog).toBeHidden()
  await expect(other).toContainText("0 a 20 (W.O.)")
})
