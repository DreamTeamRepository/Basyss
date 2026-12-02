import { expect, type Page, test } from "@playwright/test"

const randomSlug = () => `liga-${Math.random().toString(36).substring(2, 10)}`

/** Crea una organización desde la plataforma (el usuario de los tests la administra). */
const createOrganization = async (page: Page) => {
  const slug = randomSlug()
  await page.goto("/plataforma")
  await page.getByRole("button", { name: "Nueva organización" }).click()
  await page.getByPlaceholder("Liga Regional de Básquet").fill("Liga de prueba")
  await page.getByPlaceholder("liga-regional").fill(slug)
  await page.getByRole("button", { name: "Crear" }).click()
  await expect(page.getByText("Organización creada")).toBeVisible()
  return slug
}

test("Crear, editar y borrar una temporada", async ({ page }) => {
  const slug = await createOrganization(page)
  await page.goto(`/${slug}/admin/temporadas`)
  await expect(page.getByRole("heading", { name: "Temporadas" })).toBeVisible()
  await expect(page.getByText("Todavía no hay temporadas")).toBeVisible()

  // Alta
  await page.getByRole("button", { name: "Nueva temporada" }).click()
  let dialog = page.getByRole("dialog")
  await dialog.getByLabel("Nombre").fill("2027")
  await dialog.getByLabel("Inicio").fill("2027-03-01")
  await dialog.getByLabel("Fin").fill("2027-11-30")
  await dialog.getByRole("button", { name: "Crear" }).click()
  await expect(page.getByText("Creaste la temporada 2027")).toBeVisible()
  await expect(dialog).not.toBeVisible()
  const row = page.getByRole("row").filter({ hasText: "2027" })
  // El formato del mes depende del navegador ("1 mar 2027" o "1 de mar de 2027").
  await expect(row).toContainText(/1 (de )?mar\.? (de )?2027/)
  await expect(row).toContainText(/30 (de )?nov\.? (de )?2027/)

  // El nombre no se repite.
  await page.getByRole("button", { name: "Nueva temporada" }).click()
  dialog = page.getByRole("dialog")
  await dialog.getByLabel("Nombre").fill("2027")
  await dialog.getByRole("button", { name: "Crear" }).click()
  await expect(
    dialog.getByText("Ya hay una temporada 2027 en la organización"),
  ).toBeVisible()
  await dialog.getByRole("button", { name: "Cancelar" }).click()

  // Edición
  await row.getByRole("button", { name: "Editar" }).click()
  dialog = page.getByRole("dialog")
  await expect(dialog.getByLabel("Nombre")).toHaveValue("2027")
  await dialog.getByLabel("Nombre").fill("Temporada 2027")
  await dialog.getByLabel("Fin").fill("")
  await dialog.getByRole("button", { name: "Guardar" }).click()
  await expect(
    page.getByText("Guardaste la temporada Temporada 2027"),
  ).toBeVisible()
  const edited = page.getByRole("row").filter({ hasText: "Temporada 2027" })
  await expect(edited).toContainText(/Desde 1 (de )?mar\.? (de )?2027/)

  // Borrado
  await edited.getByRole("button", { name: "Borrar" }).click()
  await page.getByRole("dialog").getByRole("button", { name: "Borrar" }).click()
  await expect(
    page.getByText("Borraste la temporada Temporada 2027"),
  ).toBeVisible()
  await expect(edited).not.toBeVisible()
  await expect(page.getByText("Todavía no hay temporadas")).toBeVisible()
})

test("Crear, editar y borrar una categoría", async ({ page }) => {
  const slug = await createOrganization(page)
  await page.goto(`/${slug}/admin/categorias`)
  await expect(page.getByRole("heading", { name: "Categorías" })).toBeVisible()

  // Alta: la rama es obligatoria.
  await page.getByRole("button", { name: "Nueva categoría" }).click()
  let dialog = page.getByRole("dialog")
  await dialog.getByLabel("Nombre").fill("U13 femenino")
  await dialog.getByLabel("Edad máxima").fill("13")
  await dialog.getByRole("button", { name: "Crear" }).click()
  await expect(dialog.getByText("Elegí la rama")).toBeVisible()
  await dialog.getByLabel("Rama").click()
  await page.getByRole("option", { name: "Femenino" }).click()
  await dialog.getByRole("button", { name: "Crear" }).click()
  await expect(
    page.getByText("Creaste la categoría U13 femenino"),
  ).toBeVisible()
  await expect(dialog).not.toBeVisible()
  const row = page.getByRole("row").filter({ hasText: "U13 femenino" })
  await expect(row).toContainText("Femenino")
  await expect(row).toContainText("Hasta 13 años")

  // Edición
  await row.getByRole("button", { name: "Editar" }).click()
  dialog = page.getByRole("dialog")
  await dialog.getByLabel("Nombre").fill("U15 femenino")
  await dialog.getByLabel("Edad máxima").fill("15")
  await dialog.getByRole("button", { name: "Guardar" }).click()
  await expect(
    page.getByText("Guardaste la categoría U15 femenino"),
  ).toBeVisible()
  const edited = page.getByRole("row").filter({ hasText: "U15 femenino" })
  await expect(edited).toContainText("Hasta 15 años")

  // Borrado
  await edited.getByRole("button", { name: "Borrar" }).click()
  await page.getByRole("dialog").getByRole("button", { name: "Borrar" }).click()
  await expect(
    page.getByText("Borraste la categoría U15 femenino"),
  ).toBeVisible()
  await expect(edited).not.toBeVisible()
})
