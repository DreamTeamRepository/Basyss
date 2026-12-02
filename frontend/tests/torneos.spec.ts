import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

/** Una organización nueva con una temporada y una categoría, creadas por la API. */
async function createOrganization(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const slug = `torneos-${Math.random().toString(36).substring(2, 10)}`
  const created = await request.post(`${apiUrl}/organizations/`, {
    headers,
    data: { name: "Liga de prueba de torneos", slug },
  })
  expect(created.ok()).toBeTruthy()
  const season = await request.post(`${apiUrl}/orgs/${slug}/seasons`, {
    headers,
    data: { name: "2026" },
  })
  expect(season.ok()).toBeTruthy()
  const category = await request.post(`${apiUrl}/orgs/${slug}/categories`, {
    headers,
    data: { name: "Primera masculino", gender: "male" },
  })
  expect(category.ok()).toBeTruthy()
  return slug
}

test("Crear un torneo, cambiar su reglamento, volverlo a FIBA y borrarlo", async ({
  page,
  request,
}) => {
  const slug = await createOrganization(request)
  const name = "Apertura 2026"

  await page.goto(`/${slug}/admin`)
  await page.getByRole("link", { name: "Torneos" }).click()
  await expect(page.getByRole("heading", { name: "Torneos" })).toBeVisible()
  await expect(page.getByText("Todavía no hay torneos")).toBeVisible()

  // Alta
  await page.getByRole("button", { name: "Nuevo torneo" }).click()
  const dialog = page.getByRole("dialog")
  await dialog.getByRole("button", { name: "Crear" }).click()
  await expect(
    dialog.getByText("Escribí un nombre, por ejemplo Apertura 2027"),
  ).toBeVisible()
  await expect(dialog.getByText("Elegí la temporada")).toBeVisible()

  await dialog.getByLabel("Nombre").fill(name)
  await dialog.getByLabel("Temporada").click()
  await page.getByRole("option", { name: "2026" }).click()
  await dialog.getByLabel("Categoría").click()
  await page.getByRole("option", { name: "Primera masculino" }).click()
  await dialog.getByRole("button", { name: "Crear" }).click()

  // Lleva a la ficha, en la pestaña Reglamento, con el reglamento FIBA.
  await expect(page.getByText(`Creaste el torneo ${name}`)).toBeVisible()
  await expect(page.getByRole("heading", { name })).toBeVisible()
  await expect(
    page.getByText("Primera masculino · Temporada 2026"),
  ).toBeVisible()
  await expect(page.getByText("Reglamento FIBA", { exact: true })).toBeVisible()
  const minutes = page.getByTestId("rule-period_minutes")
  const lineup = page.getByTestId("rule-lineup_max_players")
  await expect(minutes).toContainText("10 min")
  await expect(lineup).toContainText("12")
  await expect(page.getByText("Distinto de FIBA")).toHaveCount(0)

  // Cambiar el reglamento
  await page.getByRole("button", { name: "Editar reglamento" }).click()
  await page.getByRole("textbox", { name: "Duración de cada cuarto" }).fill("0")
  await page.getByRole("button", { name: "Guardar" }).click()
  await expect(
    page.getByText("Tiene que ser un número de 1 a 20"),
  ).toBeVisible()
  await page.getByRole("textbox", { name: "Duración de cada cuarto" }).fill("8")
  await page
    .getByRole("textbox", { name: "Máximo de jugadores por alineación" })
    .fill("15")
  await page.getByRole("button", { name: "Guardar" }).click()

  await expect(page.getByText("Guardaste el reglamento")).toBeVisible()
  await expect(minutes).toContainText("8 min")
  await expect(minutes).toContainText("Distinto de FIBA")
  await expect(minutes).toContainText("FIBA: 10 min")
  await expect(lineup).toContainText("15")
  await expect(page.getByText("FIBA con 2 cambios")).toBeVisible()

  // Volver una regla al valor FIBA
  await minutes
    .getByRole("button", {
      name: "Volver al valor FIBA: Duración de cada cuarto",
    })
    .click()
  await expect(
    page.getByText("Duración de cada cuarto: volvió al valor FIBA (10 min)"),
  ).toBeVisible()
  await expect(minutes).toContainText("10 min")
  await expect(minutes).not.toContainText("Distinto de FIBA")
  await expect(lineup).toContainText("Distinto de FIBA")
  await expect(page.getByText("FIBA con 1 cambio")).toBeVisible()

  // Las pestañas navegan dentro de la ficha.
  const tabs = page.getByRole("navigation", { name: "Secciones del torneo" })
  await tabs.getByRole("link", { name: "Equipos" }).click()
  await expect(
    page.getByRole("heading", { name: "Equipos inscriptos" }),
  ).toBeVisible()
  await tabs.getByRole("link", { name: "Reglamento" }).click()
  await expect(minutes).toBeVisible()

  // En la lista
  await page.goto(`/${slug}/admin/torneos`)
  const row = page.getByRole("row").filter({ hasText: name })
  await expect(row).toContainText("2026")
  await expect(row).toContainText("Primera masculino")
  await expect(row).toContainText("FIBA con 1 cambio")

  // La temporada con un torneo no se borra.
  await page.goto(`/${slug}/admin/temporadas`)
  await page
    .getByRole("row")
    .filter({ hasText: "2026" })
    .getByRole("button", { name: "Borrar" })
    .click()
  await page.getByRole("dialog").getByRole("button", { name: "Borrar" }).click()
  await expect(
    page.getByText("No se puede borrar la temporada 2026: tiene 1 torneo"),
  ).toBeVisible()

  // Borrado
  await page.goto(`/${slug}/admin/torneos`)
  await page.getByRole("link", { name }).click()
  await page.getByRole("button", { name: "Borrar" }).click()
  await page.getByRole("dialog").getByRole("button", { name: "Borrar" }).click()
  await expect(page.getByText(`Borraste el torneo ${name}`)).toBeVisible()
  await expect(page.getByText("Todavía no hay torneos")).toBeVisible()
})
