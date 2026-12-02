import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"
import { waitForEmailHtml } from "./utils/mailpit"
import { randomEmail, randomPassword } from "./utils/random"

// E3.13: invitar al delegado desde el equipo. Al aceptar la invitación queda con la
// membresía de delegado y asignado al equipo, sin pasar por Miembros.

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

/** Una organización nueva con un equipo, creados por la API. */
async function createOrganization(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const slug = `delegado-${Math.random().toString(36).substring(2, 10)}`
  const created = await request.post(`${apiUrl}/organizations/`, {
    headers,
    data: { name: "Liga de prueba de delegados", slug },
  })
  expect(created.ok()).toBeTruthy()
  const team = await request.post(`${apiUrl}/orgs/${slug}/teams`, {
    headers,
    data: { name: "Maxikiosco Tato", short_name: "MKT" },
  })
  expect(team.ok()).toBeTruthy()
  return slug
}

test("Invitar al delegado desde el equipo: al aceptar queda asignado", async ({
  page,
  request,
  browser,
}) => {
  const slug = await createOrganization(request)
  const email = randomEmail()

  await page.goto(`/${slug}/admin/equipos`)
  const tato = page.getByRole("row").filter({ hasText: "Maxikiosco Tato" })
  await expect(tato).toContainText("Sin delegados")
  await tato
    .getByRole("button", { name: "Delegados de Maxikiosco Tato" })
    .click()

  // Sin delegados en la organización, abre en "Invitar por email".
  const dialog = page.getByRole("dialog")
  await expect(dialog.getByText("Todavía no tiene delegados.")).toBeVisible()
  await expect(
    dialog.getByRole("tab", { name: "Invitar por email" }),
  ).toHaveAttribute("aria-selected", "true")
  await dialog.getByRole("button", { name: "Invitar", exact: true }).click()
  await expect(dialog.getByText("El email no es válido")).toBeVisible()
  await dialog.getByLabel("Email del delegado").fill(email)
  await dialog.getByRole("button", { name: "Invitar", exact: true }).click()
  await expect(
    page.getByText(`Le enviamos la invitación a ${email}`),
  ).toBeVisible()

  // La invitación pendiente se ve en el diálogo y en la tabla.
  await expect(dialog.getByText("Invitación pendiente")).toBeVisible()
  await expect(dialog.getByText(email)).toBeVisible()
  await dialog.getByRole("tab", { name: "De la organización" }).click()
  await expect(
    dialog.getByText("No hay delegados en la organización."),
  ).toBeVisible()
  await dialog.getByRole("button", { name: "Listo" }).click()
  await expect(tato).toContainText(`Invitación pendiente · ${email}`)

  // El email dice de qué equipo; el link lleva a aceptar.
  const emailHtml = await waitForEmailHtml({ request, query: `to:${email}` })
  expect(emailHtml).toContain("delegado del equipo Maxikiosco Tato")
  const token = emailHtml.match(/invitacion\?token=([^"&]+)/)?.[1]
  expect(token).toBeDefined()

  // La persona invitada, sin cuenta, acepta desde el link.
  const guest = await browser.newContext({
    storageState: { cookies: [], origins: [] },
  })
  const guestPage = await guest.newPage()
  await guestPage.goto(`/invitacion?token=${token}`)
  await expect(
    guestPage.getByRole("heading", {
      name: /como Delegado de Maxikiosco Tato/,
    }),
  ).toBeVisible()
  const password = randomPassword()
  await guestPage.getByLabel("Nombre y apellido").fill("Lucía Delegada")
  await guestPage.getByLabel("Contraseña", { exact: true }).fill(password)
  await guestPage.getByLabel("Repetí la contraseña").fill(password)
  await guestPage.getByRole("button", { name: "Aceptar invitación" }).click()
  await guestPage.waitForURL(`/${slug}/admin`)
  await guest.close()

  // Quedó como delegada del equipo, sin la invitación pendiente.
  await page.reload()
  await expect(tato).toContainText("Lucía Delegada")
  await expect(tato).not.toContainText("Invitación pendiente")

  // Una invitación que se anula desde el equipo.
  const other = randomEmail()
  await tato
    .getByRole("button", { name: "Delegados de Maxikiosco Tato" })
    .click()
  await expect(
    dialog.getByRole("button", { name: "Quitar a Lucía Delegada" }),
  ).toBeVisible()
  await dialog.getByRole("tab", { name: "Invitar por email" }).click()
  await dialog.getByLabel("Email del delegado").fill(other)
  await dialog.getByRole("button", { name: "Invitar", exact: true }).click()
  await expect(
    page.getByText(`Le enviamos la invitación a ${other}`),
  ).toBeVisible()
  await dialog
    .getByRole("button", { name: `Anular la invitación a ${other}` })
    .click()
  await expect(
    page.getByText(`Anulaste la invitación a ${other}`),
  ).toBeVisible()
  await expect(dialog.getByText(other)).toHaveCount(0)
})

test("Sin email, invitar al delegado muestra el link para copiarlo", async ({
  page,
  request,
}) => {
  // Como en sin-email.spec.ts: el CI tiene Mailpit, así que se simula el modo sin email.
  await page.route("**/api/v1/utils/settings/", (route) =>
    route.fulfill({ json: { emails_enabled: false } }),
  )
  const link = "http://localhost:5173/invitacion?token=de-prueba"
  await page.route(
    "**/api/v1/orgs/*/teams/*/delegate-invitations",
    async (route) => {
      const response = await route.fetch()
      const body = await response.json()
      await route.fulfill({
        response,
        json: { ...body, invitation: { ...body.invitation, link } },
      })
    },
  )
  const slug = await createOrganization(request)
  const email = randomEmail()

  await page.goto(`/${slug}/admin/equipos`)
  await page
    .getByRole("button", { name: "Delegados de Maxikiosco Tato" })
    .click()
  const dialog = page.getByRole("dialog")
  await expect(dialog.getByText("lo copiás y se lo mandás")).toBeVisible()
  await dialog.getByLabel("Email del delegado").fill(email)
  await dialog.getByRole("button", { name: "Crear link" }).click()
  await expect(dialog.getByLabel(`Link para ${email}`)).toHaveValue(link)
  await expect(dialog.getByText("Invitación pendiente")).toBeVisible()
  await dialog.getByRole("button", { name: "Invitar a otro" }).click()
  await expect(dialog.getByLabel("Email del delegado")).toHaveValue("")
})
