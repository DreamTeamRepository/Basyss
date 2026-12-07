import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

/** Una organización nueva (real), creada por el administrador de la plataforma. */
async function createOrganization(request: APIRequestContext, name: string) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const { access_token } = await login.json()
  const slug = `demo-${Math.random().toString(36).substring(2, 10)}`
  const response = await request.post(`${apiUrl}/organizations/`, {
    headers: { Authorization: `Bearer ${access_token}` },
    data: { name: `${name} ${slug}`, slug },
  })
  expect(response.ok(), await response.text()).toBeTruthy()
  return { slug, name: `${name} ${slug}` }
}

test("El administrador de la plataforma marca una organización de demo y sus páginas públicas lo avisan", async ({
  page,
  request,
}) => {
  const demo = await createOrganization(request, "Liga de Ejemplo")
  const real = await createOrganization(request, "Liga Real")

  // Desde la plataforma, la busca y la marca como demo.
  await page.goto("/plataforma")
  await page.getByLabel("Buscar por nombre o identificador").fill(demo.slug)
  // Espera a que la tabla quede filtrada (el encabezado y la organización).
  await expect(page.getByRole("row")).toHaveCount(2)
  const row = page.getByRole("row").filter({ hasText: demo.name })
  const toggle = row.getByRole("checkbox", {
    name: `${demo.name}: organización de demo`,
  })
  await expect(toggle).not.toBeChecked()
  // El estado cambia cuando responde el servidor: click y esperar, no check().
  await toggle.click()
  await expect(
    page.getByText(`${demo.name} quedó como organización de demo`),
  ).toBeVisible()
  await expect(toggle).toBeChecked()

  // Su página pública muestra el aviso.
  await page.goto(`/${demo.slug}`)
  await expect(page.getByRole("link", { name: demo.name })).toBeVisible()
  const notice = page.getByRole("complementary", { name: "Datos de ejemplo" })
  await expect(notice).toBeVisible()
  await expect(notice).toContainText("Datos de ejemplo.")

  // Una organización real, no.
  await page.goto(`/${real.slug}`)
  await expect(page.getByRole("link", { name: real.name })).toBeVisible()
  await expect(page.getByText("Datos de ejemplo")).toHaveCount(0)

  // Si la desmarca, el aviso desaparece.
  await page.goto("/plataforma")
  await page.getByLabel("Buscar por nombre o identificador").fill(demo.slug)
  await expect(page.getByRole("row")).toHaveCount(2)
  await page
    .getByRole("checkbox", { name: `${demo.name}: organización de demo` })
    .click()
  await expect(
    page.getByText(`${demo.name} ya no es una organización de demo`),
  ).toBeVisible()
  await page.goto(`/${demo.slug}`)
  await expect(page.getByRole("link", { name: demo.name })).toBeVisible()
  await expect(page.getByText("Datos de ejemplo")).toHaveCount(0)
})
