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
 * inscriptos y la fase regular (todos contra todos).
 */
async function createTournament(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const slug = `llave-${Math.random().toString(36).substring(2, 10)}`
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
  const registrations = (
    await post(`/orgs/${slug}/tournaments/${tournament.id}/registrations`, {
      team_ids: teamIds,
    })
  ).data as Array<{ id: string; team: { id: string } }>
  const byTeam = new Map(registrations.map((r) => [r.team.id, r.id]))
  const registrationIds = teamIds.map((id) => byTeam.get(id) as string)
  const base = `/orgs/${slug}/tournaments/${tournament.id}`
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

test("Armar, regenerar y borrar la llave de la Copa de Oro", async ({
  page,
  request,
}) => {
  const { slug, tournamentId, regularGroupId, group } =
    await createTournament(request)
  await group({
    name: "Copa de Oro",
    format: "knockout",
    third_place: true,
    slots: {
      source_group_id: regularGroupId,
      from_position: 1,
      to_position: 4,
    },
  })
  const dialog = page.getByRole("dialog")

  await page.goto(`/${slug}/admin/torneos/${tournamentId}/fixture`)
  await page.getByRole("tab", { name: "Copa de Oro" }).click()
  await expect(
    page.getByText("Semis 1-4 y 2-3, final y tercer puesto."),
  ).toBeVisible()
  await page.getByRole("button", { name: "Armar llave" }).click()
  await expect(page.getByText("Armaste la llave de Copa de Oro")).toBeVisible()

  // Semis 1-4 y 2-3; la final y el tercer puesto apuntan a los cruces de las semis.
  const bracket = page.getByRole("list", { name: "Llave de Copa de Oro" })
  const semis = bracket.getByRole("listitem", { name: "Semifinal" })
  const cruce1 = semis.getByRole("article", { name: "Cruce 1" })
  await expect(cruce1.getByText("1° de Fase regular")).toBeVisible()
  await expect(cruce1.getByText("4° de Fase regular")).toBeVisible()
  const cruce2 = semis.getByRole("article", { name: "Cruce 2" })
  await expect(cruce2.getByText("2° de Fase regular")).toBeVisible()
  await expect(cruce2.getByText("3° de Fase regular")).toBeVisible()
  const final = bracket.getByRole("listitem", { name: "Final", exact: true })
  await expect(final.getByText("Ganador del cruce 1")).toBeVisible()
  await expect(final.getByText("Ganador del cruce 2")).toBeVisible()
  const third = page.getByRole("region", { name: "Tercer puesto" })
  await expect(third.getByText("Perdedor del cruce 1")).toBeVisible()
  await expect(third.getByText("Perdedor del cruce 2")).toBeVisible()
  await expect(page.getByText("4 cruces · 4 partidos")).toBeVisible()

  // Regenerar pide confirmación.
  await page.getByRole("button", { name: "Regenerar llave" }).click()
  await expect(
    dialog.getByText("¿Regenerar la llave de Copa de Oro?"),
  ).toBeVisible()
  await dialog.getByRole("button", { name: "Regenerar" }).click()
  await expect(
    page.getByText("Regeneraste la llave de Copa de Oro"),
  ).toBeVisible()
  await expect(dialog).not.toBeVisible()
  await expect(cruce1.getByText("1° de Fase regular")).toBeVisible()

  // Con la llave armada, el formato del cuadro queda fijo.
  await page.getByRole("link", { name: "Formato" }).click()
  const oro = page.getByRole("article", { name: "Copa de Oro" })
  await expect(oro.getByText("Fixture generado")).toBeVisible()

  // Borrar el fixture vuelve al estado vacío.
  await page.getByRole("link", { name: "Fixture" }).click()
  await page.getByRole("tab", { name: "Copa de Oro" }).click()
  await page.getByRole("button", { name: "Borrar fixture" }).click()
  await dialog.getByRole("button", { name: "Borrar fixture" }).click()
  await expect(
    page.getByText("Borraste el fixture de Copa de Oro"),
  ).toBeVisible()
  await expect(page.getByRole("button", { name: "Armar llave" })).toBeVisible()
})

test("Una llave de 6 al mejor de 3: los dos mejores pasan directo", async ({
  page,
  request,
}) => {
  const { slug, tournamentId, registrationIds, group } =
    await createTournament(request)
  await group({
    name: "Copa Challenger",
    format: "knockout",
    best_of: 3,
    slots: { registration_ids: registrationIds.slice(0, 6) },
  })

  await page.goto(`/${slug}/admin/torneos/${tournamentId}/fixture`)
  await page.getByRole("tab", { name: "Copa Challenger" }).click()
  await expect(
    page.getByText(
      "Cuartos 4-5 y 3-6 (el 1 y el 2 pasan directo), semis y final. Cada cruce, al mejor de 3.",
    ),
  ).toBeVisible()
  await page.getByRole("button", { name: "Armar llave" }).click()
  await expect(
    page.getByText("Armaste la llave de Copa Challenger"),
  ).toBeVisible()

  const cuartos = page
    .getByRole("list", { name: "Llave de Copa Challenger" })
    .getByRole("listitem", { name: "Cuartos de final" })
  await expect(
    cuartos.getByRole("article", { name: "Pasa directo: Maxikiosco Tato" }),
  ).toBeVisible()
  await expect(
    cuartos.getByRole("article", { name: "Pasa directo: Tiro y Gimnasia" }),
  ).toBeVisible()

  // La serie del cruce 1 (Aberturas Martoglio - MSCar): localía alternada y el 3 si
  // hace falta.
  const games = cuartos.getByRole("list", { name: "Partidos del cruce 1" })
  const rows = games.getByRole("listitem")
  await expect(rows).toHaveCount(3)
  await expect(rows.nth(0)).toContainText("Local AM")
  await expect(rows.nth(1)).toContainText("Local MSC")
  await expect(rows.nth(2)).toContainText("si hace falta")
  await expect(
    page.getByText("5 cruces · 15 partidos (5 si hace falta)"),
  ).toBeVisible()
})

test("En el celular, las rondas van una debajo de la otra sin desplazar la página", async ({
  page,
  request,
}) => {
  const { slug, tournamentId, registrationIds, group } =
    await createTournament(request)
  await group({
    name: "Copa de Oro",
    format: "knockout",
    third_place: true,
    slots: { registration_ids: registrationIds.slice(0, 4) },
  })
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(`/${slug}/admin/torneos/${tournamentId}/fixture`)
  await page.getByRole("tab", { name: "Copa de Oro" }).click()
  await page.getByRole("button", { name: "Armar llave" }).click()
  const bracket = page.getByRole("list", { name: "Llave de Copa de Oro" })
  const semis = await bracket
    .getByRole("listitem", { name: "Semifinal" })
    .boundingBox()
  const final = await bracket
    .getByRole("listitem", { name: "Final", exact: true })
    .boundingBox()
  expect(semis && final && final.y > semis.y).toBeTruthy()
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - window.innerWidth,
  )
  expect(overflow).toBeLessThanOrEqual(0)
})
