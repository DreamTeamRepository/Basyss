import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

const LIGA_EMPRESARIAL = [
  ["Maxikiosco Tato", "MKT"],
  ["Tiro y Gimnasia", "TyG"],
  ["Río Uruguay Seguros", "RUS"],
  ["Aberturas Martoglio", "AM"],
  ["MSCar", "MSC"],
  ["Balcap", "BAL"],
  ["RN19", "RN19"],
]

/**
 * Una organización nueva con el Apertura 2026, los 7 equipos de la Liga Empresarial
 * inscriptos y su fase regular (todos contra todos), más una fase final vacía.
 */
async function createTournament(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const slug = `series-${Math.random().toString(36).substring(2, 10)}`
  const post = async (path: string, data: unknown) => {
    const response = await request.post(`${apiUrl}${path}`, { headers, data })
    expect(response.ok()).toBeTruthy()
    return response.json()
  }
  await post("/organizations/", { name: "Liga Empresarial de prueba", slug })
  const season = await post(`/orgs/${slug}/seasons`, { name: "2026" })
  const category = await post(`/orgs/${slug}/categories`, {
    name: "Primera masculino",
    gender: "male",
  })
  const tournament = await post(`/orgs/${slug}/tournaments`, {
    name: "Apertura 2026",
    season_id: season.id,
    category_id: category.id,
  })
  const teamIds: string[] = []
  for (const [name, shortName] of LIGA_EMPRESARIAL) {
    teamIds.push(
      (await post(`/orgs/${slug}/teams`, { name, short_name: shortName })).id,
    )
  }
  const base = `/orgs/${slug}/tournaments/${tournament.id}`
  const registrations = (
    await post(`${base}/registrations`, { team_ids: teamIds })
  ).data as Array<{ id: string; team: { id: string } }>
  const byTeam = new Map(registrations.map((r) => [r.team.id, r.id]))
  const registrationIds = teamIds.map((id) => byTeam.get(id) as string)
  const regular = await post(`${base}/stages`, { name: "Fase regular" })
  const regularGroup = await post(`${base}/stages/${regular.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: registrationIds },
  })
  const final = await post(`${base}/stages`, { name: "Fase final" })
  const group = (body: unknown) =>
    post(`${base}/stages/${final.id}/groups`, body)
  return {
    slug,
    tournamentId: tournament.id as string,
    regularGroupId: regularGroup.id as string,
    registrationIds,
    group,
  }
}

test("Series a 1, 3, 5 o 7 partidos y el orden de los cuadros de una fase", async ({
  page,
  request,
}) => {
  const { slug, tournamentId, registrationIds, group } =
    await createTournament(request)
  await group({
    name: "Copa de Plata",
    format: "round_robin",
    slots: { registration_ids: registrationIds.slice(4) },
  })
  const dialog = page.getByRole("dialog")

  await page.goto(`/${slug}/admin/torneos/${tournamentId}/formato`)
  const final = page.getByRole("region", { name: "Fase final" })
  await final.getByRole("button", { name: "Nuevo cuadro" }).click()
  await dialog.getByLabel("Nombre").fill("Copa de Oro")
  await dialog.getByRole("radio", { name: "Eliminación" }).click()
  // Por defecto, a 1 partido con el mejor ubicado de local.
  const bestOf = dialog.getByRole("combobox", { name: "Partidos por cruce" })
  await expect(bestOf).toHaveText("A 1 partido")
  await expect(
    dialog.getByText("El mejor ubicado juega de local."),
  ).toBeVisible()
  await bestOf.click()
  await expect(page.getByRole("option")).toHaveText([
    "A 1 partido",
    "Al mejor de 3",
    "Al mejor de 5",
    "Al mejor de 7",
  ])
  await page.getByRole("option", { name: "Al mejor de 7" }).click()
  await expect(
    dialog.getByText(
      "Localía 2-2-1-1-1: el mejor ubicado es local en el 1, el 2, el 5 y el 7.",
    ),
  ).toBeVisible()
  await dialog.getByRole("radio", { name: "Equipos inscriptos" }).click()
  await dialog.getByRole("button", { name: "Ninguno" }).click()
  await dialog.getByRole("checkbox", { name: "Maxikiosco Tato" }).click()
  await dialog.getByRole("checkbox", { name: "Tiro y Gimnasia" }).click()
  await dialog.getByRole("checkbox", { name: "Río Uruguay Seguros" }).click()
  await dialog.getByRole("checkbox", { name: "Aberturas Martoglio" }).click()
  await dialog.getByRole("button", { name: "Agregar" }).click()
  await expect(
    page.getByText("Agregaste el cuadro Copa de Oro a Fase final"),
  ).toBeVisible()

  // El orden de los cupos arma los cruces.
  const oro = final.getByRole("article", { name: "Copa de Oro" })
  await expect(oro).toContainText("Cruces al mejor de 7")
  await expect(oro).toContainText("El orden arma los cruces: 1-4 y 2-3.")

  // Los cuadros se muestran en el orden de la fase y se reordenan.
  const cards = final.getByRole("article")
  await expect(cards.getByRole("heading", { level: 4 })).toHaveText([
    "Copa de Plata",
    "Copa de Oro",
  ])
  await oro.getByRole("button", { name: "Acciones de Copa de Oro" }).click()
  await expect(
    page.getByRole("menuitem", { name: "Mover después" }),
  ).toBeDisabled()
  await page.getByRole("menuitem", { name: "Mover antes" }).click()
  await expect(cards.getByRole("heading", { level: 4 })).toHaveText([
    "Copa de Oro",
    "Copa de Plata",
  ])

  // La serie al mejor de 7: localía 2-2-1-1-1 con el mejor ubicado.
  await page.getByRole("link", { name: "Fixture" }).click()
  const tabs = page.getByRole("tablist", { name: "Cuadros del torneo" })
  await expect(tabs.getByRole("tab")).toHaveText([
    "Fase regular",
    "Copa de Oro",
    "Copa de Plata",
  ])
  await tabs.getByRole("tab", { name: "Copa de Oro" }).click()
  await page.getByRole("button", { name: "Armar llave" }).click()
  await expect(page.getByText("Armaste la llave de Copa de Oro")).toBeVisible()
  const rows = page
    .getByRole("list", { name: "Partidos del cruce 1" })
    .getByRole("listitem")
  await expect(rows).toHaveCount(7)
  const locals = ["MKT", "MKT", "AM", "AM", "MKT", "AM", "MKT"]
  for (const [index, local] of locals.entries()) {
    await expect(rows.nth(index)).toContainText(`Local ${local}`)
  }
})

test("Sortear el orden del fixture y de los cruces", async ({
  page,
  request,
}) => {
  const { slug, tournamentId, regularGroupId, registrationIds, group } =
    await createTournament(request)
  await group({
    name: "Copa de Oro",
    format: "knockout",
    slots: {
      source_group_id: regularGroupId,
      from_position: 1,
      to_position: 4,
    },
  })
  await group({
    name: "Copa Challenger",
    format: "knockout",
    slots: { registration_ids: registrationIds.slice(0, 4) },
  })
  const dialog = page.getByRole("dialog")

  // Todos contra todos: sortear sin fixture lo arma directo.
  await page.goto(`/${slug}/admin/torneos/${tournamentId}/fixture`)
  await expect(
    page.getByText("Sale del orden de los cupos en Formato"),
  ).toBeVisible()
  await page.getByRole("button", { name: "Sortear el orden" }).click()
  await expect(
    page.getByText("Sorteaste el orden de Fase regular y armaste su fixture"),
  ).toBeVisible()
  const rounds = page.getByRole("list", { name: "Fechas de Fase regular" })
  await expect(rounds.getByRole("article")).toHaveCount(7)

  // Con fixture, pide confirmación porque lo reemplaza.
  await page.getByRole("button", { name: "Sortear el orden" }).click()
  await expect(dialog).toContainText("Se sortea al azar el orden de los cupos")
  await expect(dialog).toContainText(
    "se reemplaza el fixture de Fase regular (7 fechas y 21 partidos)",
  )
  await dialog.getByRole("button", { name: "Sortear" }).click()
  await expect(dialog).not.toBeVisible()
  await expect(rounds.getByRole("article")).toHaveCount(7)

  // Una llave con posiciones de otro cuadro no se sortea: la define la tabla.
  const tabs = page.getByRole("tablist", { name: "Cuadros del torneo" })
  await tabs.getByRole("tab", { name: "Copa de Oro" }).click()
  await expect(page.getByRole("button", { name: "Armar llave" })).toBeVisible()
  await expect(
    page.getByRole("button", { name: "Sortear los cruces" }),
  ).toHaveCount(0)

  // Con equipos, sí.
  await tabs.getByRole("tab", { name: "Copa Challenger" }).click()
  await page.getByRole("button", { name: "Sortear los cruces" }).click()
  await expect(
    page.getByText(
      "Sorteaste los cruces de Copa Challenger y armaste la llave",
    ),
  ).toBeVisible()
  const semis = page
    .getByRole("list", { name: "Llave de Copa Challenger" })
    .getByRole("listitem", { name: "Semifinal" })
  await expect(semis.getByRole("article")).toHaveCount(2)
  await page.getByRole("button", { name: "Sortear los cruces" }).click()
  await expect(dialog).toContainText("¿Sortear los cruces de Copa Challenger?")
  await dialog.getByRole("button", { name: "Sortear" }).click()
  await expect(dialog).not.toBeVisible()
})
