import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

/** Una organización nueva, creada por la API como administrador de la plataforma. */
async function createOrganization(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  const slug = `sedes-${Math.random().toString(36).substring(2, 10)}`
  const created = await request.post(`${apiUrl}/organizations/`, {
    headers: { Authorization: `Bearer ${access_token}` },
    data: { name: "Liga de prueba de sedes", slug },
  })
  expect(created.ok()).toBeTruthy()
  return slug
}

test("Create, edit and delete a venue", async ({ page, request }) => {
  const slug = await createOrganization(request)
  const name = "Sociedad Sportiva Devoto (SSD)"

  await page.goto(`/${slug}/admin`)
  await page.getByRole("link", { name: "Sedes" }).click()
  await expect(page.getByRole("heading", { name: "Sedes" })).toBeVisible()
  await expect(page.getByText("Todavía no hay sedes")).toBeVisible()

  // Alta
  await page.getByRole("button", { name: "Nueva sede" }).click()
  const dialog = page.getByRole("dialog")
  await dialog.getByRole("button", { name: "Cargar" }).click()
  await expect(dialog.getByText("Ingresá el nombre de la sede")).toBeVisible()

  await dialog.getByLabel("Nombre").fill(name)
  await dialog.getByLabel("Calle y número").fill("Belgrano 123")
  await dialog.getByLabel("Localidad").fill("Devoto")
  await dialog.getByLabel("Provincia").fill("Córdoba")
  await dialog
    .getByLabel("Link del mapa")
    .fill("https://maps.app.goo.gl/ejemplo")
  await dialog.getByRole("button", { name: "Cargar" }).click()

  await expect(page.getByText(`Cargaste la sede ${name}`)).toBeVisible()
  await expect(dialog).not.toBeVisible()
  const row = page.getByRole("row").filter({ hasText: name })
  await expect(row).toContainText("Belgrano 123")
  await expect(row).toContainText("Devoto, Córdoba")
  await expect(row.getByRole("link", { name: /Ver mapa/ })).toHaveAttribute(
    "href",
    "https://maps.app.goo.gl/ejemplo",
  )

  // El nombre no se repite en la organización.
  await page.getByRole("button", { name: "Nueva sede" }).click()
  await dialog.getByLabel("Nombre").fill(name.toLowerCase())
  await dialog.getByLabel("Calle y número").fill("Otra 1")
  await dialog.getByLabel("Localidad").fill("Devoto")
  await dialog.getByLabel("Provincia").fill("Córdoba")
  await dialog.getByRole("button", { name: "Cargar" }).click()
  await expect(
    dialog.getByText("Ya hay una sede con ese nombre en la organización"),
  ).toBeVisible()
  await dialog.getByRole("button", { name: "Cancelar" }).click()
  await expect(dialog).not.toBeVisible()

  // Edición
  await row.getByRole("button", { name: `Editar la sede ${name}` }).click()
  await expect(dialog.getByLabel("Nombre")).toHaveValue(name)
  await dialog.getByLabel("Calle y número").fill("Belgrano 456")
  await dialog.getByLabel("Link del mapa").fill("")
  await dialog.getByRole("button", { name: "Guardar" }).click()

  await expect(page.getByText(`Guardaste los cambios de ${name}`)).toBeVisible()
  await expect(dialog).not.toBeVisible()
  await expect(row).toContainText("Belgrano 456")
  await expect(row.getByRole("link", { name: /Ver mapa/ })).not.toBeVisible()

  // Borrado
  await row.getByRole("button", { name: `Borrar la sede ${name}` }).click()
  await dialog.getByRole("button", { name: "Borrar" }).click()

  await expect(page.getByText(`Borraste la sede ${name}`)).toBeVisible()
  await expect(page.getByRole("row").filter({ hasText: name })).toHaveCount(0)
  await expect(page.getByText("Todavía no hay sedes")).toBeVisible()
})
