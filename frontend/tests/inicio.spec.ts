import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

const TEAMS = [
  ["Maxikiosco Tato", "MKT"],
  ["Tiro y Gimnasia", "TyG"],
  ["Río Uruguay Seguros", "RUS"],
  ["Balcap", "BAL"],
]

/** Mañana, en la hora de Argentina ("2026-12-05"). */
const tomorrow = () =>
  new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Argentina/Buenos_Aires",
  }).format(new Date(Date.now() + 24 * 60 * 60 * 1000))

async function api(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  return async (path: string, data?: unknown) => {
    const response = await request.post(`${apiUrl}${path}`, {
      headers: { Authorization: `Bearer ${access_token}` },
      data,
    })
    expect(response.ok(), await response.text()).toBeTruthy()
    return response.json()
  }
}

/** Una liga con el fixture de todos contra todos generado y sin días. */
async function createLeague(request: APIRequestContext) {
  const post = await api(request)
  const slug = `inicio-${Math.random().toString(36).substring(2, 10)}`
  await post("/organizations/", { name: "Liga del Inicio", slug })
  const season = await post(`/orgs/${slug}/seasons`, { name: "2026" })
  const category = await post(`/orgs/${slug}/categories`, {
    name: "Primera",
    gender: "male",
  })
  const tournament = await post(`/orgs/${slug}/tournaments`, {
    name: "Apertura 2026",
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  const teamIds: string[] = []
  for (const [name, shortName] of TEAMS) {
    teamIds.push(
      (await post(`/orgs/${slug}/teams`, { name, short_name: shortName })).id,
    )
  }
  const registrations = (
    await post(`${t}/registrations`, { team_ids: teamIds })
  ).data as { id: string }[]
  const stage = await post(`${t}/stages`, { name: "Fase regular" })
  const group = await post(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: registrations.map((r) => r.id) },
  })
  await post(`${t}/groups/${group.id}/fixture/round-robin`)
  await post(`/orgs/${slug}/venues`, {
    name: "Club Unión",
    address: "San Martín 100",
    city: "Devoto",
    province: "Córdoba",
  })
  return { slug, tournamentId: tournament.id as string }
}

test("El Inicio del administrador: programar la próxima fecha desde el atajo y verla en los próximos partidos", async ({
  page,
  request,
}) => {
  const { slug } = await createLeague(request)
  await page.goto(`/${slug}/admin`)
  await expect(
    page.getByRole("heading", { level: 1, name: "Liga del Inicio" }),
  ).toBeVisible()
  await expect(
    page.getByRole("list", { name: "Torneos en marcha" }),
  ).toContainText("Apertura 2026 · 0 de 3 fechas")

  const shortcuts = page.getByRole("navigation", { name: "Atajos" })
  await expect(
    shortcuts.getByRole("button", { name: "Programar: 1" }),
  ).toContainText("Fecha 1 · 2 partidos")
  await expect(
    shortcuts.getByRole("link", { name: "Cargar resultados" }),
  ).toContainText("Al día")
  await expect(page.getByText("No hay partidos programados")).toBeVisible()

  // La acción principal: programar la Fecha 1 para mañana en Club Unión.
  await page
    .getByRole("button", { name: "Programar Fecha 1 de Apertura 2026" })
    .click()
  const dialog = page.getByRole("dialog")
  await expect(dialog.getByRole("heading")).toHaveText("Programar Fecha 1")
  await dialog.getByLabel("Día").fill(tomorrow())
  await dialog.getByLabel("Sede").click()
  await page.getByRole("option", { name: "Club Unión" }).click()
  await dialog.getByRole("button", { name: "Programar" }).click()
  await expect(page.getByText("Programaste la Fecha 1")).toBeVisible()

  // Aparecen en los próximos partidos, sin planillero, y el atajo pasa a la Fecha 2.
  const upcoming = page.getByRole("region", { name: "Próximos partidos" })
  await expect(
    upcoming.getByRole("button", { name: /^Asignar planillero a / }),
  ).toHaveCount(2)
  await expect(
    shortcuts.getByRole("button", { name: "Programar: 1" }),
  ).toContainText("Fecha 2")
  await expect(
    shortcuts.getByRole("button", { name: "Planilleros: 2" }),
  ).toBeVisible()

  // Desde el atajo, la lista de lo que falta y la programación del partido.
  await shortcuts.getByRole("button", { name: "Planilleros: 2" }).click()
  const pending = page.getByRole("dialog", { name: "Planilleros y sedes" })
  await expect(
    pending.getByRole("button", { name: /^Completar / }),
  ).toHaveCount(2)
  await pending
    .getByRole("button", { name: /^Completar / })
    .first()
    .click()
  await expect(page.getByRole("dialog").getByLabel("Planillero")).toBeVisible()
})

test("La búsqueda (Ctrl K) encuentra equipos sin acentos y lleva a su página en el torneo", async ({
  page,
  request,
}) => {
  const { slug, tournamentId } = await createLeague(request)
  await page.goto(`/${slug}/admin`)
  await expect(
    page.getByRole("heading", { level: 1, name: "Liga del Inicio" }),
  ).toBeVisible()

  await page.keyboard.press("Control+k")
  const search = page.getByRole("combobox", { name: "Buscar" })
  await expect(search).toBeFocused()
  await search.fill("rio uru")
  await expect(
    page.getByRole("option", { name: /Equipos: Río Uruguay Seguros/ }),
  ).toBeVisible()
  await page.keyboard.press("Enter")
  await expect(page).toHaveURL(
    new RegExp(`/${slug}/admin/torneos/${tournamentId}/equipos/`),
  )
  await expect(
    page.getByRole("heading", { name: /Río Uruguay Seguros/ }).first(),
  ).toBeVisible()

  // Las pantallas del menú también aparecen.
  await page.getByRole("button", { name: /^Buscar/ }).click()
  await search.fill("sedes")
  await page.keyboard.press("Enter")
  await expect(page).toHaveURL(new RegExp(`/${slug}/admin/sedes$`))
})

test("Una organización nueva ve los pasos para ponerse en marcha", async ({
  page,
  request,
}) => {
  const post = await api(request)
  const slug = `nueva-${Math.random().toString(36).substring(2, 10)}`
  await post("/organizations/", { name: "Liga Recién Creada", slug })

  await page.goto(`/${slug}/admin`)
  const steps = page.getByRole("region", { name: "Poné en marcha tu liga" })
  await expect(steps).toContainText("0 de 6")
  await expect(page.getByRole("navigation", { name: "Atajos" })).toHaveCount(0)
  await steps.getByRole("link", { name: "Crear temporada" }).click()
  await expect(page).toHaveURL(new RegExp(`/${slug}/admin/temporadas$`))

  await post(`/orgs/${slug}/seasons`, { name: "2026" })
  await page.goto(`/${slug}/admin`)
  await expect(steps).toContainText("1 de 6")
  await expect(
    steps.getByRole("link", { name: "Sumar una sede" }),
  ).toBeVisible()
})
