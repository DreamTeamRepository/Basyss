import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"
import { waitForEmailHtml } from "./utils/mailpit"
import { randomEmail, randomPassword } from "./utils/random"
import { logInUser } from "./utils/user"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

let dniCounter = 0
const newDni = () =>
  String(40_000_000 + (Date.now() % 1_000_000) * 10 + (dniCounter++ % 10))

/**
 * Una organización nueva con un torneo, Maxikiosco Tato y Tiro y Gimnasia inscriptos,
 * jugadores cargados y un delegado de Maxikiosco Tato (invitado y aceptado), por la API.
 */
async function createLeague(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const slug = `planteles-${Math.random().toString(36).substring(2, 10)}`
  const post = async (path: string, data: unknown) => {
    const response = await request.post(`${apiUrl}${path}`, { headers, data })
    expect(response.ok(), await response.text()).toBeTruthy()
    return response.json()
  }

  await post("/organizations/", { name: "Liga de prueba de planteles", slug })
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
  const mkt = await post(`/orgs/${slug}/teams`, {
    name: "Maxikiosco Tato",
    short_name: "MKT",
  })
  const tyg = await post(`/orgs/${slug}/teams`, {
    name: "Tiro y Gimnasia",
    short_name: "TyG",
  })
  const registrations = await post(
    `/orgs/${slug}/tournaments/${tournament.id}/registrations`,
    { team_ids: [mkt.id, tyg.id] },
  )
  const registrationOf = (teamId: string) =>
    registrations.data.find(
      (registration: { team: { id: string } }) =>
        registration.team.id === teamId,
    ).id as string

  const people: Record<string, string> = {}
  for (const [first_name, last_name, birth_date] of [
    ["Ramiro", "Zubeldía", "1994-03-11"],
    ["Tomás", "Anchorena", "1998-07-02"],
    ["Benjamín", "Quiroga", "2011-05-20"],
  ]) {
    const created = await post(`/orgs/${slug}/people`, {
      first_name,
      last_name,
      birth_date,
      document_type: "dni",
      document_number: newDni(),
      roles: ["player"],
    })
    people[last_name] = created.person_id
  }

  // El delegado: se lo invita con ese rol, acepta desde el link del email y se le
  // asigna Maxikiosco Tato.
  const delegateEmail = randomEmail()
  const delegatePassword = randomPassword()
  await post(`/orgs/${slug}/invitations`, {
    email: delegateEmail,
    role: "delegate",
  })
  const emailHtml = await waitForEmailHtml({
    request,
    query: `to:${delegateEmail}`,
  })
  const token = emailHtml.match(/invitacion\?token=([^"&]+)/)?.[1]
  expect(token).toBeDefined()
  const accepted = await request.post(`${apiUrl}/invitations/${token}/accept`, {
    data: { full_name: "Lucía Delegada", password: delegatePassword },
  })
  expect(accepted.ok()).toBeTruthy()
  const members = await request.get(`${apiUrl}/orgs/${slug}/members`, {
    headers,
  })
  const delegate = (await members.json()).data.find(
    (member: { email: string }) => member.email === delegateEmail,
  )
  await post(`/orgs/${slug}/teams/${mkt.id}/delegates`, {
    user_id: delegate.user_id,
  })

  return {
    slug,
    tournamentId: tournament.id as string,
    mktRegistrationId: registrationOf(mkt.id),
    tygRegistrationId: registrationOf(tyg.id),
    delegateEmail,
    delegatePassword,
    people,
    post,
    patch: async (path: string, data: unknown) => {
      const response = await request.patch(`${apiUrl}${path}`, {
        headers,
        data,
      })
      expect(response.ok(), await response.text()).toBeTruthy()
      return response.json()
    },
  }
}

test("Como administrador, cargar el plantel de un equipo", async ({
  page,
  request,
}) => {
  const { slug, tournamentId } = await createLeague(request)

  await page.goto(`/${slug}/admin/torneos/${tournamentId}/equipos`)
  await page.getByRole("link", { name: "Plantel de Maxikiosco Tato" }).click()
  await expect(
    page.getByRole("heading", { name: /Plantel de Maxikiosco Tato/ }),
  ).toBeVisible()
  await expect(page.getByText("No hay jugadores activos")).toBeVisible()

  // Alta de jugadores que ya están en la liga (la pestaña que no se abre sola).
  const dialog = page.getByRole("dialog")
  await page.getByRole("button", { name: "Dar de alta jugadores" }).click()
  await expect(
    dialog.getByRole("tab", { name: "Persona nueva", selected: true }),
  ).toBeVisible()
  await dialog.getByRole("tab", { name: "Ya jugó en la liga" }).click()
  await dialog.getByRole("button", { name: "Dar de alta", exact: true }).click()
  await expect(dialog.getByText("Elegí al menos un jugador")).toBeVisible()
  await dialog.getByLabel("Zubeldía, Ramiro").check()
  await dialog.getByLabel("Camiseta de Ramiro Zubeldía").fill("7")
  await dialog.getByLabel(/Quiroga, Benjamín/).check()
  await dialog.getByRole("button", { name: "Dar de alta 2 jugadores" }).click()
  await expect(
    page.getByText("Diste de alta 2 jugadores en Maxikiosco Tato"),
  ).toBeVisible()
  await expect(dialog).not.toBeVisible()
  await expect(page.getByText("2 jugadores activos")).toBeVisible()
  // El menor sin consentimiento se avisa, no se bloquea.
  const quiroga = page.getByRole("row").filter({ hasText: "Quiroga" })
  await expect(quiroga.getByText("Falta consentimiento")).toBeVisible()

  // Una persona que todavía no está en la organización.
  await page.getByRole("button", { name: "Dar de alta jugadores" }).click()
  await dialog.getByRole("tab", { name: "Persona nueva" }).click()
  await dialog.getByLabel("Nombre").fill("Faustino")
  await dialog.getByLabel("Apellido").fill("Echeverry")
  await dialog.getByLabel("Fecha de nacimiento").fill("2001-08-19")
  await dialog.getByLabel("Número de documento").fill(newDni())
  await dialog.getByLabel("Camiseta").fill("7")
  await dialog.getByRole("button", { name: "Cargar y dar de alta" }).click()
  await expect(
    dialog.getByText("La camiseta 7 ya la tiene Ramiro Zubeldía"),
  ).toBeVisible()
  await dialog.getByLabel("Camiseta").fill("23")
  await dialog.getByRole("button", { name: "Cargar y dar de alta" }).click()
  await expect(
    page.getByText("Diste de alta a Faustino Echeverry en Maxikiosco Tato"),
  ).toBeVisible()
  await expect(page.getByText("3 jugadores activos")).toBeVisible()

  // Editar la camiseta.
  await page.getByRole("button", { name: "Editar a Benjamín Quiroga" }).click()
  await dialog.getByLabel("Camiseta").fill("10")
  await dialog.getByRole("button", { name: "Guardar" }).click()
  await expect(
    page.getByText("Guardaste los cambios de Benjamín Quiroga"),
  ).toBeVisible()
  await expect(quiroga.getByText("Camiseta 10")).toBeAttached()

  // Dar de baja: sale de los activos y queda en el historial.
  await page
    .getByRole("button", { name: "Dar de baja a Faustino Echeverry" })
    .click()
  await dialog.getByRole("button", { name: "Dar de baja" }).click()
  await expect(
    page.getByText(/Diste de baja a Faustino Echeverry desde el/),
  ).toBeVisible()
  await expect(page.getByText("2 jugadores activos")).toBeVisible()
  await expect(
    page.getByRole("row").filter({ hasText: "Echeverry" }),
  ).toHaveCount(0)
  await page.getByLabel("Mostrar también los de baja").check()
  await expect(
    page
      .getByRole("row")
      .filter({ hasText: "Echeverry" })
      .getByText(/De baja desde el/),
  ).toBeVisible()

  // Borrar una carga por error (solo el administrador).
  await page
    .getByRole("button", { name: "Borrar a Ramiro Zubeldía del plantel" })
    .click()
  await dialog.getByRole("button", { name: "Borrar" }).click()
  await expect(
    page.getByText("Borraste a Ramiro Zubeldía del plantel"),
  ).toBeVisible()
  await expect(page.getByText("1 jugador activo")).toBeVisible()
})

test.describe("Como delegado", () => {
  test.use({ storageState: { cookies: [], origins: [] } })

  test("carga el plantel de su equipo y no puede tocar el de otro", async ({
    page,
    request,
  }) => {
    const {
      slug,
      tournamentId,
      tygRegistrationId,
      delegateEmail,
      delegatePassword,
      post,
      people,
    } = await createLeague(request)
    // Ramiro Zubeldía ya juega en Tiro y Gimnasia.
    await post(
      `/orgs/${slug}/tournaments/${tournamentId}/registrations/${tygRegistrationId}/roster`,
      { players: [{ person_id: people.Zubeldía }] },
    )
    await logInUser(page, delegateEmail, delegatePassword)

    // Acceso directo desde el inicio de la organización.
    await page.goto(`/${slug}/admin`)
    await expect(
      page.getByRole("heading", { name: "Tus equipos" }),
    ).toBeVisible()
    await page
      .getByRole("link", {
        name: "Plantel de Maxikiosco Tato en Apertura 2026",
      })
      .click()
    await expect(
      page.getByRole("heading", { name: /Plantel de Maxikiosco Tato/ }),
    ).toBeVisible()

    const dialog = page.getByRole("dialog")
    // Arma su plantel cargando a cada jugador: "Persona nueva" se abre sola.
    await page.getByRole("button", { name: "Dar de alta jugadores" }).click()
    await dialog.getByLabel("Nombre").fill("Faustino")
    await dialog.getByLabel("Apellido").fill("Echeverry")
    await dialog.getByLabel("Fecha de nacimiento").fill("2001-08-19")
    await dialog.getByLabel("Número de documento").fill(newDni())
    await dialog.getByLabel("Camiseta").fill("23")
    await dialog.getByRole("button", { name: "Cargar y dar de alta" }).click()
    await expect(
      page.getByText("Diste de alta a Faustino Echeverry en Maxikiosco Tato"),
    ).toBeVisible()
    await expect(page.getByText("1 jugador activo")).toBeVisible()

    // Y elige a uno que ya jugó en la liga. El que juega en Tiro y Gimnasia no
    // aparece (sin pases), ni el que ya cargó.
    await page.getByRole("button", { name: "Dar de alta jugadores" }).click()
    await dialog.getByRole("tab", { name: "Ya jugó en la liga" }).click()
    await expect(dialog.getByLabel("Anchorena, Tomás")).toBeVisible()
    await expect(dialog.getByLabel("Zubeldía, Ramiro")).toHaveCount(0)
    await expect(dialog.getByLabel("Echeverry, Faustino")).toHaveCount(0)
    await dialog.getByLabel("Anchorena, Tomás").check()
    await dialog.getByLabel("Camiseta de Tomás Anchorena").fill("5")
    await dialog.getByRole("button", { name: "Dar de alta 1 jugador" }).click()
    await expect(
      page.getByText("Diste de alta a Tomás Anchorena en Maxikiosco Tato"),
    ).toBeVisible()
    await expect(page.getByText("2 jugadores activos")).toBeVisible()
    // Borrar es del administrador: el delegado da de baja.
    await expect(
      page.getByRole("button", {
        name: "Borrar a Tomás Anchorena del plantel",
      }),
    ).toHaveCount(0)

    // En la pestaña Equipos solo entra al plantel de su equipo.
    await page.getByRole("link", { name: "Equipos inscriptos" }).click()
    await expect(
      page.getByRole("row").filter({ hasText: "Maxikiosco Tato" }),
    ).toContainText("Tu equipo")
    const tyg = page.getByRole("row").filter({ hasText: "Tiro y Gimnasia" })
    await expect(tyg).toBeVisible()
    await expect(tyg.getByRole("link")).toHaveCount(0)

    // Y si llega al de otro equipo, lo ve pero no lo puede cambiar.
    await page.goto(
      `/${slug}/admin/torneos/${tournamentId}/equipos/${tygRegistrationId}`,
    )
    await expect(
      page.getByRole("heading", { name: /Plantel de Tiro y Gimnasia/ }),
    ).toBeVisible()
    await expect(
      page.getByText(
        "Lo gestionan el administrador y los delegados de Tiro y Gimnasia.",
      ),
    ).toBeVisible()
    await expect(
      page.getByRole("button", { name: "Dar de alta jugadores" }),
    ).toHaveCount(0)
    await expect(
      page.getByRole("button", { name: "Sumar al cuerpo técnico" }),
    ).toHaveCount(0)
  })
})

test("Como administrador, cargar el cuerpo técnico", async ({
  page,
  request,
}) => {
  const { slug, tournamentId, mktRegistrationId } = await createLeague(request)
  await page.goto(
    `/${slug}/admin/torneos/${tournamentId}/equipos/${mktRegistrationId}`,
  )
  const staff = page.getByRole("region", { name: "Cuerpo técnico" })
  await expect(staff.getByText("No hay cuerpo técnico activo")).toBeVisible()

  // El DT, como persona nueva: sin camiseta.
  const dialog = page.getByRole("dialog")
  await staff.getByRole("button", { name: "Sumar al cuerpo técnico" }).click()
  await expect(dialog.getByRole("radio", { name: /^DT/ })).toBeChecked()
  await expect(dialog.getByLabel("Camiseta")).toHaveCount(0)
  await dialog.getByLabel("Nombre").fill("Julieta")
  await dialog.getByLabel("Apellido").fill("Novaretto")
  await dialog.getByLabel("Fecha de nacimiento").fill("1985-06-14")
  await dialog.getByLabel("Número de documento").fill(newDni())
  await dialog.getByRole("button", { name: "Cargar y sumar como DT" }).click()
  await expect(
    page.getByText("Julieta Novaretto es DT de Maxikiosco Tato"),
  ).toBeVisible()
  await expect(
    staff.getByRole("row").filter({ hasText: "Novaretto" }),
  ).toContainText("DT")
  // El cuerpo técnico no cuenta como jugador.
  await expect(page.getByText("0 jugadores activos")).toBeVisible()

  // Un asistente, de los que ya pasaron por la liga. Con DT, ese rol no se elige.
  await staff.getByRole("button", { name: "Sumar al cuerpo técnico" }).click()
  await expect(dialog.getByRole("radio", { name: /^DT/ })).toBeDisabled()
  await expect(dialog.getByRole("radio", { name: /^Asistente/ })).toBeChecked()
  await dialog.getByRole("tab", { name: "Ya pasó por la liga" }).click()
  await dialog.getByRole("radio", { name: "Anchorena, Tomás" }).check()
  await dialog.getByRole("button", { name: "Sumar como Asistente" }).click()
  await expect(
    page.getByText("Tomás Anchorena es asistente de Maxikiosco Tato"),
  ).toBeVisible()

  // Cambiar de DT: se da de baja al anterior.
  await staff
    .getByRole("button", { name: "Dar de baja a Julieta Novaretto como DT" })
    .click()
  await dialog.getByRole("button", { name: "Dar de baja" }).click()
  await expect(
    page.getByText(/Diste de baja a Julieta Novaretto desde el/),
  ).toBeVisible()
  await expect(
    staff.getByRole("row").filter({ hasText: "Novaretto" }),
  ).toHaveCount(0)
  await staff.getByRole("button", { name: "Sumar al cuerpo técnico" }).click()
  await expect(dialog.getByRole("radio", { name: /^DT/ })).toBeEnabled()
})

/** El día de Argentina (UTC−3) dentro de `days` días, como "aaaa-mm-dd". */
const argentinaDay = (days: number) =>
  new Date(Date.now() - 3 * 3_600_000 + days * 86_400_000)
    .toISOString()
    .slice(0, 10)

/** "07/03". */
const dayMonth = (day: string) => `${day.slice(8, 10)}/${day.slice(5, 7)}`

test("Las altas cierran cuando empiezan los playoffs", async ({
  page,
  request,
}) => {
  const {
    slug,
    tournamentId,
    mktRegistrationId,
    tygRegistrationId,
    post,
    patch,
  } = await createLeague(request)
  const tournament = `/orgs/${slug}/tournaments/${tournamentId}`
  const stage = await post(`${tournament}/stages`, { name: "Playoffs" })
  const group = await post(`${tournament}/stages/${stage.id}/groups`, {
    name: "Final",
    format: "knockout",
    slots: { registration_ids: [mktRegistrationId, tygRegistrationId] },
  })
  const fixture = await post(
    `${tournament}/groups/${group.id}/fixture/knockout`,
    undefined,
  )
  const game = fixture.rounds[0].games[0]
  const schedule = (day: string) =>
    patch(`${tournament}/games/${game.id}`, {
      scheduled_at: `${day}T20:00:00`,
    })
  const addButton = page.getByRole("button", { name: "Dar de alta jugadores" })

  // Con la final mañana, todavía se puede dar de alta.
  const tomorrow = argentinaDay(1)
  await schedule(tomorrow)
  await page.goto(
    `/${slug}/admin/torneos/${tournamentId}/equipos/${mktRegistrationId}`,
  )
  await expect(
    page.getByText(
      `Las altas cierran el ${dayMonth(tomorrow)}, cuando empiezan los playoffs.`,
    ),
  ).toBeVisible()
  await expect(addButton).toBeEnabled()

  // Con la final hoy, las altas cerraron.
  const today = argentinaDay(0)
  await schedule(today)
  await page.reload()
  await expect(
    page.getByText(
      `Las altas cerraron el ${dayMonth(today)}, cuando empezaron los playoffs.`,
    ),
  ).toBeVisible()
  await expect(addButton).toBeDisabled()
})
