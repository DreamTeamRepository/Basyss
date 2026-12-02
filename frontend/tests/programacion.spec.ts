import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"
import { waitForEmailHtml } from "./utils/mailpit"
import { randomEmail, randomPassword } from "./utils/random"
import { logInUser } from "./utils/user"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

const LIGA_EMPRESARIAL = [
  ["Maxikiosco Tato", "MKT"],
  ["Tiro y Gimnasia", "TyG"],
  ["Río Uruguay Seguros", "RUS"],
  ["Aberturas Martoglio", "AM"],
  ["MSCar", "MSC"],
  ["Balcap", "BAL"],
  ["RN19", "RN19"],
]

let dniCounter = 0
const newDni = () =>
  String(30_000_000 + (Date.now() % 1_000_000) * 10 + (dniCounter++ % 10))

/**
 * La Liga Empresarial por la API: torneo, equipos, la fase regular con el fixture
 * generado, la sede SSD, un árbitro y una planillera (invitada y aceptada).
 */
async function createLeague(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const slug = `programacion-${Math.random().toString(36).substring(2, 10)}`
  const call = async (
    method: "post" | "patch",
    path: string,
    data: unknown,
  ) => {
    const response = await request[method](`${apiUrl}${path}`, {
      headers,
      data,
    })
    expect(response.ok(), await response.text()).toBeTruthy()
    return response.json()
  }
  const post = (path: string, data?: unknown) => call("post", path, data)

  await post("/organizations/", { name: "Liga Empresarial de prueba", slug })
  const season = await post(`/orgs/${slug}/seasons`, { name: "2026" })
  const category = await post(`/orgs/${slug}/categories`, {
    name: "Primera masculino",
    gender: "male",
  })
  const tournament = await post(`/orgs/${slug}/tournaments`, {
    name: "Apertura 2026",
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  const teamIds: string[] = []
  for (const [name, shortName] of LIGA_EMPRESARIAL) {
    teamIds.push(
      (await post(`/orgs/${slug}/teams`, { name, short_name: shortName })).id,
    )
  }
  const registrations = (
    await post(`${t}/registrations`, { team_ids: teamIds })
  ).data as { id: string; team: { id: string } }[]
  const byTeam = new Map(registrations.map((r) => [r.team.id, r.id]))
  const stage = await post(`${t}/stages`, { name: "Fase regular" })
  const group = await post(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: teamIds.map((id) => byTeam.get(id)) },
  })
  const fixture = await post(`${t}/groups/${group.id}/fixture/round-robin`)
  await post(`/orgs/${slug}/venues`, {
    name: "Sociedad Sportiva Devoto (SSD)",
    address: "Bv. 25 de Mayo 450",
    city: "Devoto",
    province: "Córdoba",
  })
  await post(`/orgs/${slug}/people`, {
    first_name: "Juan",
    last_name: "Silbato",
    birth_date: "1988-04-02",
    document_type: "dni",
    document_number: newDni(),
    roles: ["referee"],
  })

  // La planillera: se la invita con ese rol y acepta desde el link del email.
  const scorekeeperEmail = randomEmail()
  const scorekeeperPassword = randomPassword()
  await post(`/orgs/${slug}/invitations`, {
    email: scorekeeperEmail,
    role: "scorekeeper",
  })
  const emailHtml = await waitForEmailHtml({
    request,
    query: `to:${scorekeeperEmail}`,
  })
  const token = emailHtml.match(/invitacion\?token=([^"&]+)/)?.[1]
  expect(token).toBeDefined()
  const accepted = await request.post(`${apiUrl}/invitations/${token}/accept`, {
    data: { full_name: "Ana Planillera", password: scorekeeperPassword },
  })
  expect(accepted.ok()).toBeTruthy()

  return {
    slug,
    tournamentId: tournament.id as string,
    t,
    fixture,
    call,
    scorekeeperEmail,
    scorekeeperPassword,
  }
}

test("Programar una fecha entera, un partido y ver los avisos y la vista por día", async ({
  page,
  request,
}) => {
  const { slug, tournamentId } = await createLeague(request)
  const dialog = page.getByRole("dialog")

  await page.goto(`/${slug}/admin/torneos/${tournamentId}/fixture`)
  const rounds = page.getByRole("list", { name: "Fechas de Fase regular" })
  const first = rounds.getByRole("article", { name: "Fecha 1" })
  await expect(first.getByText("Sin programar")).toHaveCount(3)

  // El atajo: la Fecha 1 el sábado 7/3 en SSD, cada hora y media desde las 19.
  await first.getByRole("button", { name: "Programar fecha" }).click()
  await expect(dialog.getByRole("heading")).toHaveText("Programar Fecha 1")
  await dialog.getByRole("button", { name: "Programar" }).click()
  await expect(dialog.getByText("Elegí el día")).toBeVisible()
  await dialog.getByLabel("Día").fill("2026-03-07")
  await dialog.getByLabel("Sede").click()
  await page
    .getByRole("option", { name: "Sociedad Sportiva Devoto (SSD)" })
    .click()
  await expect(dialog.getByRole("listitem")).toHaveText([
    /19:00.*TyG vs\. RN19/,
    /20:30.*BAL vs\. RUS/,
    /22:00.*AM vs\. MSC/,
  ])
  await dialog.getByRole("button", { name: "Programar" }).click()
  await expect(page.getByText("Programaste la Fecha 1")).toBeVisible()
  await expect(dialog).not.toBeVisible()
  const games = first.getByRole("list", { name: "Partidos de la Fecha 1" })
  await expect(games.getByRole("listitem")).toHaveText([
    /Sáb 7\/3 · 19:00 · Sociedad Sportiva Devoto \(SSD\)/,
    /Sáb 7\/3 · 20:30/,
    /Sáb 7\/3 · 22:00/,
  ])

  // Un partido: árbitro y planillera.
  await first.getByRole("button", { name: "Programar TyG vs. RN19" }).click()
  await expect(dialog).toContainText("TyG vs. RN19 · Fecha 1")
  await expect(dialog.getByLabel("Hora")).toHaveValue("19:00")
  await dialog.getByLabel("Planillero").click()
  await page.getByRole("option", { name: "Ana Planillera" }).click()
  await dialog.getByLabel("Juan Silbato").check()
  await dialog.getByRole("button", { name: "Guardar" }).click()
  await expect(
    page.getByText("Guardaste la programación de TyG vs. RN19 · Fecha 1"),
  ).toBeVisible()
  await expect(games.getByRole("listitem").first()).toContainText(
    "Árbitros: Juan Silbato · Planillero: Ana Planillera",
  )

  // Un día sin hora no se guarda.
  const third = rounds.getByRole("article", { name: "Fecha 3" })
  await third.getByRole("button", { name: "Programar AM vs. TyG" }).click()
  await dialog.getByLabel("Día").fill("2026-03-07")
  await dialog.getByRole("button", { name: "Guardar" }).click()
  await expect(dialog.getByText("Indicá la hora, o borrá el día")).toBeVisible()

  // A las 20 en SSD se pisa con los de la Fecha 1: avisa, pero se guarda.
  await dialog.getByLabel("Hora").fill("20:00")
  await dialog.getByLabel("Sede").click()
  await page
    .getByRole("option", { name: "Sociedad Sportiva Devoto (SSD)" })
    .click()
  await dialog.getByRole("button", { name: "Guardar" }).click()
  await expect(page.getByText(/Revisá los \d avisos/)).toBeVisible()
  await expect(
    third.getByRole("list", { name: "Avisos" }).first(),
  ).toContainText(
    "Sociedad Sportiva Devoto (SSD) tiene otro partido a la misma hora: Fecha 1 de Fase regular, a las 19:00",
  )
  await expect(
    games.getByRole("listitem").first().getByRole("list", { name: "Avisos" }),
  ).toContainText("Fecha 3 de Fase regular, a las 20:00")

  // Por día: los cuatro del sábado, en orden; los demás, sin día.
  await page.getByRole("tab", { name: "Por día" }).click()
  const saturday = page.getByRole("region", {
    name: "Sábado, 7 de marzo de 2026",
  })
  await expect(saturday).toContainText("4 partidos")
  await expect(
    saturday.getByRole("listitem").filter({ hasText: /vs\./ }),
  ).toHaveText([
    /19:00Tiro y Gimnasia vs\. RN19/,
    /20:00Aberturas Martoglio vs\. Tiro y Gimnasia/,
    /20:30Balcap vs\. Río Uruguay Seguros/,
    /22:00Aberturas Martoglio vs\. MSCar/,
  ])
  await expect(page.getByRole("region", { name: "Sin día" })).toContainText(
    "17 partidos",
  )
  await page.getByLabel("Desde").fill("2026-03-08")
  await expect(page.getByText("No hay partidos con esos filtros")).toBeVisible()
})

test.describe("Como planillera", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("Ve sus partidos en Inicio", async ({ page, request }) => {
    const { slug, t, fixture, call, scorekeeperEmail, scorekeeperPassword } =
      await createLeague(request)
    const login = await request.post(`${apiUrl}/login/access-token`, {
      form: { username: scorekeeperEmail, password: scorekeeperPassword },
    })
    const { access_token } = await login.json()
    const me = await request.get(`${apiUrl}/users/me`, {
      headers: { Authorization: `Bearer ${access_token}` },
    })
    const { id: userId } = await me.json()
    const game = fixture.rounds[0].games[0]
    await call("patch", `${t}/games/${game.id}`, {
      scheduled_at: "2026-03-07T19:00:00",
      scorekeeper_user_id: userId,
    })

    await logInUser(page, scorekeeperEmail, scorekeeperPassword)
    await page.goto(`/${slug}/admin`)
    await expect(
      page.getByRole("heading", { name: "Tus partidos" }),
    ).toBeVisible()
    await expect(page.getByText("Pronto: torneos")).toHaveCount(0)
    const saturday = page.getByRole("region", {
      name: "Sábado, 7 de marzo de 2026",
    })
    await expect(saturday.getByRole("listitem")).toHaveCount(1)
    await expect(saturday.getByRole("listitem")).toContainText(
      "19:00Tiro y Gimnasia vs. RN19",
    )
    await expect(saturday.getByRole("listitem")).toContainText("Planillero")
    // El link del partido lleva al fixture; el de la mesa (E7.5), a cargarlo.
    await expect(
      saturday.getByRole("link", { name: /^Mesa de / }),
    ).toBeVisible()
    await saturday.getByRole("link").filter({ hasNotText: "Mesa" }).click()
    await expect(page).toHaveURL(/\/fixture$/)
  })
})
