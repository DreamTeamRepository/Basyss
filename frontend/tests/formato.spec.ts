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

/** Una organización nueva con un torneo y los 7 equipos de la Liga Empresarial inscriptos. */
async function createTournament(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const slug = `formato-${Math.random().toString(36).substring(2, 10)}`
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
  await post(`/orgs/${slug}/tournaments/${tournament.id}/registrations`, {
    team_ids: teamIds,
  })
  return { slug, tournamentId: tournament.id as string }
}

test("Armar el formato de la Liga Empresarial: fase regular, Copa de Oro y Copa de Plata", async ({
  page,
  request,
}) => {
  const { slug, tournamentId } = await createTournament(request)
  const dialog = page.getByRole("dialog")

  await page.goto(`/${slug}/admin/torneos/${tournamentId}`)
  await page.getByRole("link", { name: "Formato" }).click()
  await expect(page.getByText("Todavía no hay fases")).toBeVisible()

  // Fase regular, con las validaciones del formulario.
  await page.getByRole("button", { name: "Nueva fase" }).click()
  await dialog.getByRole("button", { name: "Agregar" }).click()
  await expect(dialog.getByText("Escribí el nombre de la fase")).toBeVisible()
  await dialog.getByLabel("Nombre").fill("Fase regular")
  await dialog.getByRole("button", { name: "Agregar" }).click()
  await expect(page.getByText("Agregaste la fase Fase regular")).toBeVisible()
  await expect(dialog).not.toBeVisible()

  // Su cuadro: todos contra todos a una rueda, con todos los inscriptos.
  const regular = page.getByRole("region", { name: "Fase regular" })
  await regular.getByRole("button", { name: "Nuevo cuadro" }).click()
  await expect(dialog.getByLabel("Nombre")).toHaveValue("Fase regular")
  await expect(
    dialog.getByRole("radio", { name: "Todos contra todos" }),
  ).toBeChecked()
  await expect(dialog.getByRole("radio", { name: "A una rueda" })).toBeChecked()
  await expect(
    dialog.getByRole("radio", { name: "Equipos inscriptos" }),
  ).toBeChecked()
  await expect(dialog.getByText("7 de 7 elegidos")).toBeVisible()
  await dialog.getByRole("button", { name: "Agregar" }).click()
  await expect(
    page.getByText("Agregaste el cuadro Fase regular a Fase regular"),
  ).toBeVisible()

  const regularGroup = regular.getByRole("article", { name: "Fase regular" })
  await expect(regularGroup).toContainText("Todos contra todos, a una rueda")
  const regularSlots = regularGroup.getByRole("list", {
    name: "Cupos de Fase regular",
  })
  await expect(regularSlots.getByRole("listitem")).toHaveCount(7)
  // Los inscriptos llegan por nombre; Maxikiosco Tato sube un lugar.
  await expect(regularSlots.getByRole("listitem").nth(2)).toContainText(
    "Maxikiosco Tato",
  )
  await regularGroup
    .getByRole("button", { name: "Subir Maxikiosco Tato" })
    .click()
  await expect(regularSlots.getByRole("listitem").nth(1)).toContainText(
    "Maxikiosco Tato",
  )

  // Fase final: Copa de Oro y Copa de Plata, en paralelo.
  await page.getByRole("button", { name: "Nueva fase" }).click()
  await dialog.getByLabel("Nombre").fill("Fase final")
  await dialog.getByRole("button", { name: "Agregar" }).click()
  await expect(page.getByText("Agregaste la fase Fase final")).toBeVisible()
  const final = page.getByRole("region", { name: "Fase final" })
  await expect(final).toContainText("Sin cuadros")

  await final.getByRole("button", { name: "Nuevo cuadro" }).click()
  await dialog.getByLabel("Nombre").fill("Copa de Oro")
  await dialog.getByRole("radio", { name: "Eliminación" }).click()
  await dialog
    .getByRole("checkbox", { name: "Partido por el tercer puesto" })
    .click()
  // Propone las posiciones libres de Fase regular: de la 1 a la 7.
  await expect(
    dialog.getByRole("radio", { name: "Posiciones de un cuadro anterior" }),
  ).toBeChecked()
  await expect(dialog.getByLabel("Desde la posición")).toHaveValue("1")
  await expect(dialog.getByLabel("Hasta la posición")).toHaveValue("7")
  await dialog.getByLabel("Hasta la posición").fill("4")
  await dialog.getByRole("button", { name: "Agregar" }).click()
  await expect(
    page.getByText("Agregaste el cuadro Copa de Oro a Fase final"),
  ).toBeVisible()

  const oro = final.getByRole("article", { name: "Copa de Oro" })
  await expect(oro).toContainText("Eliminación: semis, final y tercer puesto")
  const oroSlots = oro.getByRole("list", { name: "Cupos de Copa de Oro" })
  await expect(oroSlots.getByRole("listitem")).toHaveText([
    /1° de Fase regular/,
    /2° de Fase regular/,
    /3° de Fase regular/,
    /4° de Fase regular/,
  ])

  await final.getByRole("button", { name: "Nuevo cuadro" }).click()
  await dialog.getByLabel("Nombre").fill("Copa de Plata")
  await expect(dialog.getByLabel("Desde la posición")).toHaveValue("5")
  await expect(dialog.getByLabel("Hasta la posición")).toHaveValue("7")
  await dialog.getByRole("button", { name: "Agregar" }).click()
  await expect(
    page.getByText("Agregaste el cuadro Copa de Plata a Fase final"),
  ).toBeVisible()
  const plata = final.getByRole("article", { name: "Copa de Plata" })
  await expect(plata).toContainText("Todos contra todos, a una rueda")
  await expect(
    plata
      .getByRole("list", { name: "Cupos de Copa de Plata" })
      .getByRole("listitem"),
  ).toHaveText([
    /5° de Fase regular/,
    /6° de Fase regular/,
    /7° de Fase regular/,
  ])
  await expect(final).toContainText("2 cuadros en paralelo")

  // Un cupo no puede apuntar a una posición que el cuadro de origen no tiene.
  await plata
    .getByRole("button", { name: "Agregar cupos a Copa de Plata" })
    .click()
  await dialog
    .getByRole("radio", { name: "Posiciones de un cuadro anterior" })
    .click()
  await dialog.getByLabel("Desde la posición").fill("8")
  await dialog.getByLabel("Hasta la posición").fill("8")
  await dialog.getByRole("button", { name: "Agregar" }).click()
  await expect(
    dialog.getByText("Fase regular tiene 7 cupos: no hay posición 8"),
  ).toBeVisible()
  await dialog.getByRole("button", { name: "Cancelar" }).click()
  await expect(dialog).not.toBeVisible()

  // El fixture todavía no se generó: un lugar por cuadro.
  await page.getByRole("link", { name: "Fixture" }).click()
  const tabs = page.getByRole("tablist", { name: "Cuadros del torneo" })
  await expect(tabs.getByRole("tab")).toHaveText([
    "Fase regular",
    "Copa de Oro",
    "Copa de Plata",
  ])
  await expect(
    page.getByText("Todavía no se generó el fixture de este cuadro"),
  ).toBeVisible()
  await tabs.getByRole("tab", { name: "Copa de Oro" }).click()
  await expect(
    page.getByText("Eliminación: semis, final y tercer puesto · 4 cupos"),
  ).toBeVisible()
  await expect(
    page.getByText("Todavía no se generó el fixture de este cuadro"),
  ).toBeVisible()
})
