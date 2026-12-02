import {
  type APIRequestContext,
  expect,
  type Page,
  test,
} from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"
import { randomEmail } from "./utils/random.ts"

// Producción no tiene email (#100). El CI sí (Mailpit), así que se simula: la configuración
// pública dice que no hay email y, como haría el backend sin email, la invitación vuelve
// con el link.

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

const withoutEmails = async (page: Page) => {
  await page.route("**/api/v1/utils/settings/", (route) =>
    route.fulfill({ json: { emails_enabled: false } }),
  )
}

async function createOrganization(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  const slug = `sin-email-${Math.random().toString(36).substring(2, 10)}`
  const created = await request.post(`${apiUrl}/organizations/`, {
    headers: { Authorization: `Bearer ${access_token}` },
    data: { name: "Liga sin email", slug },
  })
  expect(created.ok()).toBeTruthy()
  return slug
}

test.describe("Sin sesión", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("Login hides password recovery without emails", async ({ page }) => {
    await withoutEmails(page)
    await page.goto("/login")
    await expect(page.getByRole("button", { name: "Ingresar" })).toBeVisible()
    await expect(
      page.getByRole("link", { name: "¿Te olvidaste la contraseña?" }),
    ).toHaveCount(0)
  })

  test("Password recovery explains who to ask without emails", async ({
    page,
  }) => {
    await withoutEmails(page)
    await page.goto("/recover-password")
    await expect(
      page.getByText("pedile a un administrador de la plataforma"),
    ).toBeVisible()
    await expect(page.getByRole("button", { name: "Continuar" })).toHaveCount(0)
    await page.getByRole("link", { name: "Volver a ingresar" }).click()
    await page.waitForURL("/login")
  })
})

test("Invite shows a link to copy without emails", async ({
  page,
  request,
}) => {
  // En el CI la app corre en http://backend:8000, que no es un contexto seguro: ahí el
  // navegador no tiene navigator.clipboard. Se reemplaza por un doble que guarda lo copiado.
  await page.addInitScript(() => {
    Object.defineProperty(navigator, "clipboard", {
      value: {
        writeText: async (text: string) => {
          ;(window as unknown as { copied: string }).copied = text
        },
      },
    })
  })
  await withoutEmails(page)
  const link = "http://localhost:5173/invitacion?token=de-prueba"
  await page.route("**/api/v1/orgs/*/invitations", async (route) => {
    if (route.request().method() !== "POST") return route.fallback()
    const response = await route.fetch()
    await route.fulfill({
      response,
      json: { ...(await response.json()), link },
    })
  })
  const slug = await createOrganization(request)
  const email = randomEmail()

  await page.goto(`/${slug}/admin/miembros`)
  await page.getByRole("button", { name: "Invitar" }).click()
  const dialog = page.getByRole("dialog")
  await expect(dialog.getByText("lo copiás y se lo mandás")).toBeVisible()
  await dialog.getByLabel("Email").fill(email)
  await dialog.getByRole("combobox").click()
  await page.getByRole("option", { name: "Planillero" }).click()
  await dialog.getByRole("button", { name: "Crear link" }).click()

  await expect(dialog.getByLabel(`Link para ${email}`)).toHaveValue(link)
  await dialog.getByRole("button", { name: "Copiar link" }).click()
  await expect(page.getByText("Link copiado")).toBeVisible()
  expect(
    await page.evaluate(() => (window as unknown as { copied: string }).copied),
  ).toBe(link)

  await dialog.getByRole("button", { name: "Listo" }).click()
  await expect(dialog).not.toBeVisible()
  await expect(page.getByRole("row").filter({ hasText: email })).toBeVisible()
})
