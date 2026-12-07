import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

// Un PNG de 1×1 (naranja), para no depender de un archivo.
const LOGO = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z/C/HgAGgwJ/lK3Q6wAAAABJRU5ErkJggg==",
  "base64",
)

const randomCode = () => Math.random().toString(36).substring(2, 10)

async function adminHeaders(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  return { Authorization: `Bearer ${access_token}` }
}

/** Una organización con un torneo, creados por la API. Devuelve su slug y el torneo. */
async function createTournament(request: APIRequestContext, planCode?: string) {
  const headers = await adminHeaders(request)
  const slug = `sponsor-${randomCode()}`
  const created = await request.post(`${apiUrl}/organizations/`, {
    headers,
    data: {
      name: "Liga de prueba del sponsor",
      slug,
      ...(planCode ? { plan_code: planCode } : {}),
    },
  })
  expect(created.ok()).toBeTruthy()
  const season = await request.post(`${apiUrl}/orgs/${slug}/seasons`, {
    headers,
    data: { name: "2026" },
  })
  const category = await request.post(`${apiUrl}/orgs/${slug}/categories`, {
    headers,
    data: { name: "Primera masculino", gender: "male" },
  })
  const tournament = await request.post(`${apiUrl}/orgs/${slug}/tournaments`, {
    headers,
    data: {
      name: "Apertura 2026",
      season_id: (await season.json()).id,
      category_id: (await category.json()).id,
    },
  })
  expect(tournament.ok()).toBeTruthy()
  return { slug, tournamentId: (await tournament.json()).id as string }
}

test("El administrador carga el sponsor del torneo con su logo", async ({
  page,
  request,
}) => {
  const { slug, tournamentId } = await createTournament(request)
  const sponsor = "Panadería La Espiga"

  await page.goto(`/${slug}/admin/torneos/${tournamentId}`)
  await page
    .getByRole("navigation", { name: "Secciones del torneo" })
    .getByRole("link", { name: "Sponsor" })
    .click()
  await expect(page.getByRole("heading", { name: "Sponsor" })).toBeVisible()

  // Sin nombre no se puede subir el logo.
  await expect(page.getByRole("button", { name: "Subir logo" })).toBeDisabled()
  await page.getByRole("button", { name: "Cargar sponsor" }).click()
  await expect(page.getByText("Escribí el nombre del sponsor")).toBeVisible()

  await page.getByLabel("Nombre del sponsor").fill(sponsor)
  await page.getByRole("button", { name: "Cargar sponsor" }).click()
  await expect(page.getByText(`Guardaste el sponsor ${sponsor}`)).toBeVisible()

  const preview = page.getByRole("region", { name: "Vista previa" })
  await expect(preview.getByText(`Presentado por ${sponsor}`)).toBeVisible()

  const chooser = page.waitForEvent("filechooser")
  await page.getByRole("button", { name: "Subir logo" }).click()
  await (await chooser).setFiles({
    name: "logo.png",
    mimeType: "image/png",
    buffer: LOGO,
  })
  await expect(page.getByText("Logo actualizado")).toBeVisible()
  await expect(page.getByRole("button", { name: "Cambiar logo" })).toBeVisible()
  await expect(
    preview.getByRole("img", { name: `Logo de ${sponsor}` }),
  ).toBeVisible()

  // La página pública del torneo lo muestra.
  await page.goto(`/${slug}/torneos/${tournamentId}`)
  await expect(
    page.getByRole("heading", { name: "Apertura 2026" }),
  ).toBeVisible()
  await expect(page.getByText(`Presentado por ${sponsor}`)).toBeVisible()
  await expect(
    page.getByRole("img", { name: `Logo de ${sponsor}` }),
  ).toBeVisible()

  // Sacarlo lo saca también de la página pública.
  await page.goto(`/${slug}/admin/torneos/${tournamentId}/sponsor`)
  await page.getByRole("button", { name: "Sacar sponsor" }).click()
  await expect(page.getByText(`Sacaste el sponsor ${sponsor}`)).toBeVisible()
  await expect(page.getByLabel("Nombre del sponsor")).toHaveValue("")
  await page.goto(`/${slug}/torneos/${tournamentId}`)
  await expect(
    page.getByRole("heading", { name: "Apertura 2026" }),
  ).toBeVisible()
  await expect(page.getByText("Presentado por")).toHaveCount(0)
})

test("Con un plan sin el sponsor, la pantalla lo explica", async ({
  page,
  request,
}) => {
  const headers = await adminHeaders(request)
  const code = `plan-${randomCode()}`
  const plan = await request.post(`${apiUrl}/plans/`, {
    headers,
    data: { code, name: `Sin sponsor ${code}`, features: ["public_site"] },
  })
  expect(plan.ok()).toBeTruthy()
  const { slug, tournamentId } = await createTournament(request, code)

  await page.goto(`/${slug}/admin/torneos/${tournamentId}/sponsor`)
  await expect(
    page.getByRole("heading", {
      name: "El plan no incluye el sponsor del torneo",
    }),
  ).toBeVisible()
  await expect(page.getByLabel("Nombre del sponsor")).toHaveCount(0)
})
