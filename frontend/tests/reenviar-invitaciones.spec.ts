import {
  type APIRequestContext,
  type Browser,
  expect,
  type Page,
  test,
} from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"
import { waitForEmailHtml } from "./utils/mailpit"
import { randomEmail, randomPassword } from "./utils/random"

// E3.15: reenviar una invitación pendiente desde Miembros y desde el diálogo de delegados
// del equipo. Renueva el vencimiento y el link: el anterior deja de servir.

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

/** Una organización nueva con un equipo, creados por la API. */
async function createOrganization(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const slug = `reenviar-${Math.random().toString(36).substring(2, 10)}`
  const created = await request.post(`${apiUrl}/organizations/`, {
    headers,
    data: { name: "Liga de prueba de invitaciones", slug },
  })
  expect(created.ok()).toBeTruthy()
  const team = await request.post(`${apiUrl}/orgs/${slug}/teams`, {
    headers,
    data: { name: "Maxikiosco Tato", short_name: "MKT" },
  })
  expect(team.ok()).toBeTruthy()
  return { slug, headers }
}

const tokenOf = (html: string) => html.match(/invitacion\?token=([^"&]+)/)?.[1]

/** El token del último email a esa dirección, esperando a que sea distinto de `previous`. */
async function nextToken(
  request: APIRequestContext,
  email: string,
  previous?: string,
) {
  let token: string | undefined
  await expect(async () => {
    token = tokenOf(await waitForEmailHtml({ request, query: `to:${email}` }))
    expect(token).toBeDefined()
    expect(token).not.toBe(previous)
  }).toPass({ timeout: 10_000 })
  return token as string
}

/** Abre el link en una sesión sin loguear. */
async function openAsGuest(browser: Browser, token: string) {
  const guest = await browser.newContext({
    storageState: { cookies: [], origins: [] },
  })
  const guestPage = await guest.newPage()
  await guestPage.goto(`/invitacion?token=${token}`)
  return { guest, guestPage }
}

test("Reenviar una invitación desde Miembros: el link anterior deja de servir", async ({
  page,
  request,
  browser,
}) => {
  const { slug, headers } = await createOrganization(request)
  const email = randomEmail()
  const invited = await request.post(`${apiUrl}/orgs/${slug}/invitations`, {
    headers,
    data: { email, role: "scorekeeper" },
  })
  expect(invited.ok()).toBeTruthy()
  const firstToken = await nextToken(request, email)

  await page.goto(`/${slug}/admin/miembros`)
  const row = page.getByRole("row").filter({ hasText: email })
  await expect(row).toContainText("Pendiente")
  await expect(
    row.getByRole("button", { name: `Anular la invitación a ${email}` }),
  ).toBeVisible()
  await row
    .getByRole("button", { name: `Reenviar la invitación a ${email}` })
    .click()
  await expect(
    page.getByText(`Reenviamos la invitación a ${email}`),
  ).toBeVisible()
  // Sigue siendo la misma invitación, pendiente.
  await expect(row).toHaveCount(1)
  await expect(row).toContainText("Pendiente")

  // Le llegó otro email con un link nuevo; el anterior ya no sirve.
  const token = await nextToken(request, email, firstToken)
  const old = await openAsGuest(browser, firstToken)
  await expect(
    old.guestPage.getByText("No encontramos esta invitación"),
  ).toBeVisible()
  await old.guest.close()
  const fresh = await openAsGuest(browser, token)
  await expect(
    fresh.guestPage.getByRole("heading", { name: /como Planillero/ }),
  ).toBeVisible()
  await fresh.guest.close()
})

test("Reenviar la invitación al delegado desde el equipo: al aceptar queda asignado", async ({
  page,
  request,
  browser,
}) => {
  const { slug } = await createOrganization(request)
  const email = randomEmail()

  await page.goto(`/${slug}/admin/equipos`)
  const tato = page.getByRole("row").filter({ hasText: "Maxikiosco Tato" })
  await tato
    .getByRole("button", { name: "Delegados de Maxikiosco Tato" })
    .click()
  const dialog = page.getByRole("dialog")
  await dialog.getByLabel("Email del delegado").fill(email)
  await dialog.getByRole("button", { name: "Invitar", exact: true }).click()
  await expect(
    page.getByText(`Le enviamos la invitación a ${email}`),
  ).toBeVisible()
  const firstToken = await nextToken(request, email)

  await dialog
    .getByRole("button", { name: `Reenviar la invitación a ${email}` })
    .click()
  await expect(
    page.getByText(`Reenviamos la invitación a ${email}`),
  ).toBeVisible()
  await expect(dialog.getByText("Invitación pendiente")).toBeVisible()
  await dialog.getByRole("button", { name: "Listo" }).click()

  // La persona acepta con el link nuevo y queda como delegada del equipo.
  const token = await nextToken(request, email, firstToken)
  const { guest, guestPage } = await openAsGuest(browser, token)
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

  await page.reload()
  await expect(tato).toContainText("Lucía Delegada")
  await expect(tato).not.toContainText("Invitación pendiente")
})

/** Como en sin-email.spec.ts: el CI tiene Mailpit, así que se simula el modo sin email. */
async function withoutEmails(page: Page, link: string) {
  await page.route("**/api/v1/utils/settings/", (route) =>
    route.fulfill({ json: { emails_enabled: false } }),
  )
  await page.route("**/api/v1/orgs/*/invitations/*/resend", async (route) => {
    const response = await route.fetch()
    await route.fulfill({
      response,
      json: { ...(await response.json()), link },
    })
  })
}

test("Sin email, reenviar muestra el link nuevo para copiarlo", async ({
  page,
  request,
}) => {
  const link = "http://localhost:5173/invitacion?token=de-prueba"
  await withoutEmails(page, link)
  const { slug, headers } = await createOrganization(request)
  const email = randomEmail()
  const invited = await request.post(`${apiUrl}/orgs/${slug}/invitations`, {
    headers,
    data: { email, role: "coach" },
  })
  expect(invited.ok()).toBeTruthy()

  await page.goto(`/${slug}/admin/miembros`)
  await page
    .getByRole("button", { name: `Reenviar la invitación a ${email}` })
    .click()
  const dialog = page.getByRole("dialog")
  await expect(
    dialog.getByRole("heading", { name: "Link nuevo" }),
  ).toBeVisible()
  await expect(dialog.getByText("El link anterior ya no sirve")).toBeVisible()
  await expect(dialog.getByLabel(`Link para ${email}`)).toHaveValue(link)
  await dialog.getByRole("button", { name: "Listo" }).click()
  await expect(dialog).not.toBeVisible()
})
