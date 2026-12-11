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

/** Elige la provincia y busca la ciudad en el selector (E13.1). */
const chooseCity = async (
  page: Page,
  province: string,
  search: string,
  option: RegExp,
) => {
  await page.getByRole("combobox", { name: "Provincia" }).click()
  await page.getByRole("option", { name: province, exact: true }).click()
  await page.getByRole("combobox", { name: "Ciudad", exact: true }).click()
  await page.getByRole("combobox", { name: "Buscar la ciudad" }).fill(search)
  await page.getByRole("option", { name: option }).click()
}

test("Cargar la ciudad desde los datos de la organización", async ({
  page,
}) => {
  const slug = await createOrganization(page)
  await page.goto(`/${slug}/admin`)
  await page.getByRole("link", { name: "Datos", exact: true }).click()
  await expect(
    page.getByRole("heading", { name: "Datos de la organización" }),
  ).toBeVisible()
  await expect(
    page.getByRole("link", {
      name: "Servicio Georef – argentina.gob.ar/georef",
    }),
  ).toBeVisible()
  // Sin provincia, la ciudad no se puede elegir.
  await expect(
    page.getByRole("combobox", { name: "Ciudad", exact: true }),
  ).toBeDisabled()

  // La búsqueda no distingue tildes ni mayúsculas, y cada ciudad va con su
  // departamento.
  await chooseCity(
    page,
    "Córdoba",
    "villa maria",
    /^Villa María · General San Martín/,
  )
  await expect(
    page.getByRole("combobox", { name: "Ciudad", exact: true }),
  ).toHaveText("Villa María · General San Martín")
  await page.getByRole("button", { name: "Guardar" }).click()
  await expect(
    page.getByText("Guardaste los datos de la organización"),
  ).toBeVisible()

  // Con el teclado: flechas y Enter.
  await page.reload()
  await expect(
    page.getByRole("combobox", { name: "Ciudad", exact: true }),
  ).toHaveText("Villa María · General San Martín")
  await page.getByRole("combobox", { name: "Ciudad", exact: true }).click()
  const search = page.getByRole("combobox", { name: "Buscar la ciudad" })
  await expect(search).toBeFocused()
  // La lista se abre en un diálogo con nombre (axe: aria-dialog-name).
  await expect(
    page.getByRole("dialog", { name: "Elegir la ciudad" }),
  ).toBeVisible()
  await search.fill("villa nueva")
  await expect(
    page.getByRole("option", { name: /^Villa Nueva · General San Martín/ }),
  ).toBeVisible()
  await search.press("Enter")
  await expect(
    page.getByRole("combobox", { name: "Ciudad", exact: true }),
  ).toHaveText("Villa Nueva · General San Martín")
  await chooseCity(page, "Córdoba", "VILLA MARÍA", /^Villa María · General/)
  await page.getByRole("button", { name: "Guardar" }).click()
  await expect(
    page.getByText("Guardaste los datos de la organización"),
  ).toBeVisible()

  // Se ve en el inicio público.
  await page.goto(`/${slug}`)
  await expect(page.getByText("Villa María, Córdoba")).toBeVisible()
})

test("Cargar y cambiar la ciudad desde la plataforma", async ({ page }) => {
  const slug = randomSlug()
  await page.goto("/plataforma")
  await page.getByRole("button", { name: "Nueva organización" }).click()
  await page.getByPlaceholder("Liga Regional de Básquet").fill("Liga de prueba")
  await page.getByPlaceholder("liga-regional").fill(slug)
  await chooseCity(page, "Córdoba", "villa maria", /^Villa María · General/)
  await page.getByRole("button", { name: "Crear" }).click()
  await expect(page.getByText("Organización creada")).toBeVisible()

  // En la lista se ve y se edita.
  await page.getByLabel("Buscar por nombre o identificador").fill(slug)
  // Con la búsqueda aplicada queda solo esa fila (y la del encabezado): si no, la
  // tabla se vuelve a dibujar y el diálogo se cierra.
  await expect(page.getByRole("row")).toHaveCount(2, { timeout: 10_000 })
  const row = page.getByRole("row").filter({ hasText: slug })
  await expect(row).toContainText("Villa María, Córdoba")
  // Con la columna de la ciudad, la tabla entra entera y la página no se ensancha
  // (antes, "Desactivar" quedaba cortado a 1440 px).
  expect(
    await page.evaluate(() => {
      const table = document.querySelector("table")?.parentElement
      return (
        document.documentElement.scrollWidth <= window.innerWidth &&
        !!table &&
        table.scrollWidth <= table.clientWidth
      )
    }),
  ).toBe(true)
  await row.getByRole("button", { name: "Editar Liga de prueba" }).click()
  const dialog = page.getByRole("dialog")
  await chooseCity(page, "Santa Fe", "rosario", /^Rosario · Rosario/)
  await dialog.getByRole("button", { name: "Guardar" }).click()
  await expect(row).toContainText("Rosario, Santa Fe")
})

test("Asociar una categoría a una categoría de ranking", async ({ page }) => {
  const slug = await createOrganization(page)
  await page.goto(`/${slug}/admin/categorias`)
  await page.getByRole("button", { name: "Nueva categoría" }).click()
  const dialog = page.getByRole("dialog")
  await dialog.getByLabel("Nombre").fill("Masters")
  await dialog.getByRole("combobox", { name: "Rama" }).click()
  await page.getByRole("option", { name: "Masculino" }).click()
  await dialog.getByRole("combobox", { name: "Categoría de ranking" }).click()
  // Solo las de la misma rama.
  await expect(
    page.getByRole("option", { name: "Libre femenino" }),
  ).toHaveCount(0)
  await page.getByRole("option", { name: "Maxi +35 masculino" }).click()
  await dialog.getByRole("button", { name: "Crear" }).click()
  await expect(page.getByText("Creaste la categoría Masters")).toBeVisible()
  const row = page.getByRole("row").filter({ hasText: "Masters" })
  await expect(row).toContainText("Maxi +35 masculino")

  // Una mixta no se asocia.
  await row.getByRole("button", { name: "Editar la categoría Masters" }).click()
  await dialog.getByRole("combobox", { name: "Rama" }).click()
  await page.getByRole("option", { name: "Mixto" }).click()
  await expect(
    dialog.getByRole("combobox", { name: "Categoría de ranking" }),
  ).toBeDisabled()
  await expect(
    dialog.getByText("Las categorías mixtas no entran en el ranking."),
  ).toBeVisible()
  await dialog.getByRole("button", { name: "Guardar" }).click()
  await expect(page.getByText("Guardaste la categoría Masters")).toBeVisible()
  await expect(row).not.toContainText("masculino")
})

test("El catálogo de categorías de ranking en la plataforma", async ({
  page,
}) => {
  await page.goto("/plataforma")
  await page.getByRole("link", { name: "Categorías de ranking" }).click()
  await expect(
    page.getByRole("heading", { name: "Categorías de ranking" }),
  ).toBeVisible()
  const female = page.getByRole("region", { name: "Femenino" })
  await expect(
    female.getByRole("form", { name: "Libre femenino" }),
  ).toBeVisible()

  const name = `Maxi +${Math.floor(Math.random() * 900) + 100}`
  const form = page.getByRole("form", { name: "Nueva categoría de ranking" })
  await form.getByLabel("Nombre").fill(name)
  await form.getByRole("combobox", { name: "Rama" }).click()
  await page.getByRole("option", { name: "Femenino" }).click()
  await form.getByLabel("Edad mínima").fill("45")
  await form.getByRole("button", { name: "Sumar categoría" }).click()
  await expect(page.getByText(`Sumaste ${name} femenino`)).toBeVisible()

  const created = female.getByRole("form", { name: `${name} femenino` })
  await created.getByLabel("Edad mínima").fill("")
  await created
    .getByRole("button", { name: `Guardar ${name} femenino` })
    .click()
  await expect(page.getByText(`Guardaste ${name} femenino`)).toBeVisible()
})
