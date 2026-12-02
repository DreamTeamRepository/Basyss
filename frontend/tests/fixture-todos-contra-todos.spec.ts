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
 * Una organización nueva con un torneo, esos equipos inscriptos y su fase regular: un
 * cuadro todos contra todos con todos los inscriptos, a `legs` ruedas.
 */
async function createRegularSeason(
  request: APIRequestContext,
  teams: string[][],
  legs = 1,
) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const slug = `fixture-${Math.random().toString(36).substring(2, 10)}`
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
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  const teamIds: string[] = []
  for (const [name, shortName] of teams) {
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
    legs,
    slots: { registration_ids: teamIds.map((id) => byTeam.get(id)) },
  })
  return { slug, tournamentId: tournament.id as string, post, t, group }
}

test("Generar, regenerar y borrar el fixture de la fase regular y de la Copa de Plata", async ({
  page,
  request,
}) => {
  const { slug, tournamentId, post, t, group } = await createRegularSeason(
    request,
    LIGA_EMPRESARIAL,
  )
  const final = await post(`${t}/stages`, { name: "Fase final" })
  await post(`${t}/stages/${final.id}/groups`, {
    name: "Copa de Plata",
    format: "round_robin",
    slots: { source_group_id: group.id, from_position: 5, to_position: 7 },
  })
  const dialog = page.getByRole("dialog")

  await page.goto(`/${slug}/admin/torneos/${tournamentId}/fixture`)
  await expect(
    page.getByText(
      "Todos contra todos a una rueda: 7 fechas, 21 partidos, una fecha libre por equipo.",
    ),
  ).toBeVisible()
  await page.getByRole("button", { name: "Generar fixture" }).click()
  await expect(
    page.getByText(
      "Generaste el fixture de Fase regular: 7 fechas y 21 partidos",
    ),
  ).toBeVisible()

  const rounds = page.getByRole("list", { name: "Fechas de Fase regular" })
  await expect(rounds.getByRole("article")).toHaveCount(7)
  await expect(
    page.getByText("7 fechas · 21 partidos · una fecha libre por equipo"),
  ).toBeVisible()
  const first = rounds.getByRole("article", { name: "Fecha 1" })
  const games = first.getByRole("list", { name: "Partidos de la Fecha 1" })
  await expect(games.getByRole("listitem")).toHaveText([
    /Tiro y Gimnasia.*vs\..*RN19/,
    /Balcap.*vs\..*Río Uruguay Seguros/,
    /Aberturas Martoglio.*vs\..*MSCar/,
  ])
  await expect(first).toContainText("Libre:")
  await expect(first).toContainText("Maxikiosco Tato")
  // Cada equipo, una sola fecha libre.
  for (const [name] of LIGA_EMPRESARIAL) {
    await expect(
      rounds.getByText("Libre:").locator("..").filter({ hasText: name }),
    ).toHaveCount(1)
  }

  // Regenerar pide confirmación y arma lo mismo.
  await page.getByRole("button", { name: "Regenerar" }).click()
  await expect(dialog).toContainText(
    "Se borra el fixture de Fase regular (7 fechas y 21 partidos)",
  )
  await dialog.getByRole("button", { name: "Cancelar" }).click()
  await expect(dialog).not.toBeVisible()
  await page.getByRole("button", { name: "Regenerar" }).click()
  await dialog.getByRole("button", { name: "Regenerar" }).click()
  await expect(
    page.getByText("Regeneraste el fixture de Fase regular"),
  ).toBeVisible()
  await expect(dialog).not.toBeVisible()
  await expect(rounds.getByRole("article")).toHaveCount(7)

  // Copa de Plata: cupos de posición, todavía sin equipo.
  const tabs = page.getByRole("tablist", { name: "Cuadros del torneo" })
  await tabs.getByRole("tab", { name: "Copa de Plata" }).click()
  await expect(
    page.getByText(
      "Todos contra todos a una rueda: 3 fechas, 3 partidos, una fecha libre por equipo. Los cupos que salen de otro cuadro se cruzan igual y se completan cuando ese cuadro termine.",
    ),
  ).toBeVisible()
  await page.getByRole("button", { name: "Generar fixture" }).click()
  await expect(
    page.getByText(
      "Generaste el fixture de Copa de Plata: 3 fechas y 3 partidos",
    ),
  ).toBeVisible()
  const plata = page.getByRole("list", { name: "Fechas de Copa de Plata" })
  await expect(plata.getByRole("article")).toHaveCount(3)
  const plataFirst = plata.getByRole("article", { name: "Fecha 1" })
  await expect(plataFirst.getByRole("listitem")).toHaveText(
    /6° de Fase regular.*vs\..*7° de Fase regular/,
  )
  await expect(plataFirst).toContainText("Libre:5° de Fase regular")

  // Borrar el fixture vuelve al estado vacío.
  await page.getByRole("button", { name: "Borrar fixture" }).click()
  await expect(dialog).toContainText(
    "¿Borrar el fixture de Copa de Plata (3 fechas y 3 partidos)?",
  )
  await dialog.getByRole("button", { name: "Borrar" }).click()
  await expect(
    page.getByText("Borraste el fixture de Copa de Plata"),
  ).toBeVisible()
  await expect(
    page.getByText("Todavía no se generó el fixture de este cuadro"),
  ).toBeVisible()
})

test("Un todos contra todos a dos ruedas se muestra por rueda", async ({
  page,
  request,
}) => {
  const { slug, tournamentId } = await createRegularSeason(
    request,
    LIGA_EMPRESARIAL.slice(0, 4),
    2,
  )
  await page.goto(`/${slug}/admin/torneos/${tournamentId}/fixture`)
  await expect(
    page.getByText(
      "Todos contra todos a dos ruedas, con la localía invertida en la segunda: 6 fechas, 12 partidos.",
    ),
  ).toBeVisible()
  await page.getByRole("button", { name: "Generar fixture" }).click()
  await expect(page.getByText("6 fechas · 12 partidos")).toBeVisible()

  const firstLeg = page.getByRole("region", { name: "Primera rueda" })
  const secondLeg = page.getByRole("region", { name: "Segunda rueda" })
  await expect(firstLeg.getByRole("article")).toHaveCount(3)
  await expect(secondLeg.getByRole("article")).toHaveCount(3)
  // La Fecha 4 repite la Fecha 1 con la localía invertida.
  await expect(
    firstLeg.getByRole("article", { name: "Fecha 1" }).getByRole("listitem"),
  ).toHaveText([
    /Maxikiosco Tato.*vs\..*Aberturas Martoglio/,
    /Tiro y Gimnasia.*vs\..*Río Uruguay Seguros/,
  ])
  await expect(
    secondLeg.getByRole("article", { name: "Fecha 4" }).getByRole("listitem"),
  ).toHaveText([
    /Aberturas Martoglio.*vs\..*Maxikiosco Tato/,
    /Río Uruguay Seguros.*vs\..*Tiro y Gimnasia/,
  ])
  await expect(page.getByText("Libre:")).toHaveCount(0)
})
