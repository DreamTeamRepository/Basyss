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
import { logInUser } from "./utils/user"

/**
 * Aceptación de la etapa 3 (#40): el formato actual de la Liga Empresarial armado
 * entero desde la interfaz, de la temporada a la Fecha 1 programada. Por la API solo se
 * crean la organización y los usuarios (un delegado y una planillera, que entran por
 * invitación).
 */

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
const TOURNAMENT = "Liga Empresarial 2026"
const SSD = "Sociedad Sportiva Devoto (SSD)"

let dniCounter = 0
const newDni = () =>
  String(30_000_000 + (Date.now() % 1_000_000) * 10 + (dniCounter++ % 10))

type User = { email: string; password: string; name: string }

/** La organización vacía y sus dos usuarios, que aceptan la invitación del email. */
async function createOrganization(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  expect(login.ok()).toBeTruthy()
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const slug = `liga-empresarial-${Math.random().toString(36).substring(2, 10)}`
  const created = await request.post(`${apiUrl}/organizations/`, {
    headers,
    data: { name: "Liga Empresarial de Básquet", slug },
  })
  expect(created.ok()).toBeTruthy()

  const invite = async (role: string, name: string): Promise<User> => {
    const email = randomEmail()
    const password = randomPassword()
    const invitation = await request.post(
      `${apiUrl}/orgs/${slug}/invitations`,
      { headers, data: { email, role } },
    )
    expect(invitation.ok()).toBeTruthy()
    const html = await waitForEmailHtml({ request, query: `to:${email}` })
    const token = html.match(/invitacion\?token=([^"&]+)/)?.[1]
    expect(token).toBeDefined()
    const accepted = await request.post(
      `${apiUrl}/invitations/${token}/accept`,
      { data: { full_name: name, password } },
    )
    expect(accepted.ok()).toBeTruthy()
    return { email, password, name }
  }

  return {
    slug,
    delegate: await invite("delegate", "Marcos Delegado"),
    scorekeeper: await invite("scorekeeper", "Ana Planillera"),
  }
}

/** Otra sesión, con otro usuario. */
async function signIn(browser: Browser, user: User) {
  const context = await browser.newContext({
    storageState: { cookies: [], origins: [] },
  })
  const page = await context.newPage()
  await logInUser(page, user.email, user.password)
  return { context, page }
}

async function chooseOption(
  page: Page,
  label: string,
  option: string | RegExp,
) {
  await page.getByRole("dialog").getByLabel(label).click()
  await page.getByRole("option", { name: option }).click()
}

test("El formato actual de la Liga Empresarial, de la temporada a la Fecha 1 programada", async ({
  page,
  browser,
  request,
}) => {
  test.setTimeout(300_000)
  const { slug, delegate, scorekeeper } = await createOrganization(request)
  const dialog = page.getByRole("dialog")

  // --- Temporada y categoría ------------------------------------------------------
  await page.goto(`/${slug}/admin`)
  await page.getByRole("link", { name: "Temporadas" }).click()
  await page.getByRole("button", { name: "Nueva temporada" }).click()
  await dialog.getByLabel("Nombre").fill("2026")
  await dialog.getByLabel("Inicio").fill("2026-03-01")
  await dialog.getByRole("button", { name: "Crear" }).click()
  await expect(page.getByText("Creaste la temporada 2026")).toBeVisible()

  await page.getByRole("link", { name: "Categorías", exact: true }).click()
  await page.getByRole("button", { name: "Nueva categoría" }).click()
  await dialog.getByLabel("Nombre").fill("Primera masculino")
  await chooseOption(page, "Rama", "Masculino")
  await dialog.getByRole("button", { name: "Crear" }).click()
  await expect(
    page.getByText("Creaste la categoría Primera masculino"),
  ).toBeVisible()

  // --- Sede -----------------------------------------------------------------------
  await page.getByRole("link", { name: "Sedes" }).click()
  await page.getByRole("button", { name: "Nueva sede" }).click()
  await dialog.getByLabel("Nombre").fill(SSD)
  await dialog.getByLabel("Calle y número").fill("Bv. Sarmiento 50")
  await dialog.getByLabel("Localidad").fill("Devoto")
  await dialog.getByLabel("Provincia").fill("Córdoba")
  await dialog.getByRole("button", { name: "Cargar" }).click()
  await expect(page.getByText(`Cargaste la sede ${SSD}`)).toBeVisible()

  // --- Equipos y el delegado de MKT -----------------------------------------------
  await page.getByRole("link", { name: "Equipos" }).click()
  for (const [name, shortName] of LIGA_EMPRESARIAL) {
    await page.getByRole("button", { name: "Nuevo equipo" }).click()
    await dialog.getByLabel("Nombre").fill(name)
    await dialog.getByLabel("Sigla").fill(shortName)
    await dialog.getByRole("button", { name: "Cargar" }).click()
    await expect(page.getByText(`Cargaste el equipo ${name}`)).toBeVisible()
    await expect(dialog).not.toBeVisible()
  }
  await expect(page.getByText("7 equipos", { exact: true })).toBeVisible()
  const mkt = page.getByRole("row").filter({ hasText: "Maxikiosco Tato" })
  await mkt
    .getByRole("button", { name: "Delegados de Maxikiosco Tato" })
    .click()
  await chooseOption(page, "Asignar un delegado", /Marcos Delegado/)
  await dialog.getByRole("button", { name: "Asignar" }).click()
  await expect(
    page.getByText(
      "Asignaste a Marcos Delegado como delegado de Maxikiosco Tato",
    ),
  ).toBeVisible()
  await dialog.getByRole("button", { name: "Listo" }).click()
  await expect(mkt).toContainText("Marcos Delegado")

  // --- El árbitro, como persona de la organización --------------------------------
  await page.getByRole("link", { name: "Personas" }).first().click()
  await page.getByRole("button", { name: "Cargar persona" }).click()
  await dialog.getByLabel("Árbitro").check()
  await dialog.getByLabel("Nombre").fill("Juan")
  await dialog.getByLabel("Apellido").fill("Silbato")
  await dialog.getByLabel("Fecha de nacimiento").fill("1985-03-01")
  await dialog.getByLabel("Número de documento").fill(newDni())
  await dialog.getByRole("button", { name: "Cargar" }).click()
  await expect(page.getByText("Cargaste a Juan Silbato")).toBeVisible()

  // --- Torneo con reglamento propio: cuartos de 8 minutos -------------------------
  await page.getByRole("link", { name: "Torneos" }).click()
  await page.getByRole("button", { name: "Nuevo torneo" }).click()
  await dialog.getByLabel("Nombre").fill(TOURNAMENT)
  await chooseOption(page, "Temporada", "2026")
  await chooseOption(page, "Categoría", "Primera masculino")
  await dialog.getByRole("button", { name: "Crear" }).click()
  await expect(page.getByText(`Creaste el torneo ${TOURNAMENT}`)).toBeVisible()
  await expect(page.getByRole("heading", { name: TOURNAMENT })).toBeVisible()
  await page.getByRole("button", { name: "Editar reglamento" }).click()
  await page.getByRole("textbox", { name: "Duración de cada cuarto" }).fill("8")
  await page.getByRole("button", { name: "Guardar" }).click()
  await expect(page.getByText("Guardaste el reglamento")).toBeVisible()
  await expect(page.getByTestId("rule-period_minutes")).toContainText("8 min")
  await expect(page.getByText("FIBA con 1 cambio")).toBeVisible()
  const tournamentUrl = page.url().replace(/\/[^/]*$/, "")
  const tabs = page.getByRole("navigation", { name: "Secciones del torneo" })

  // --- Inscripción ----------------------------------------------------------------
  await tabs.getByRole("link", { name: "Equipos" }).click()
  await page.getByRole("button", { name: "Inscribir equipos" }).click()
  await dialog.getByRole("button", { name: "Todos" }).click()
  await dialog.getByRole("button", { name: "Inscribir 7 equipos" }).click()
  await expect(
    page.getByText(`Inscribiste 7 equipos en ${TOURNAMENT}`),
  ).toBeVisible()

  // --- El delegado carga el plantel de su equipo ----------------------------------
  const asDelegate = await signIn(browser, delegate)
  const dp = asDelegate.page
  await dp.goto(`/${slug}/admin`)
  await dp
    .getByRole("link", { name: `Plantel de Maxikiosco Tato en ${TOURNAMENT}` })
    .click()
  await expect(
    dp.getByRole("heading", { name: /Plantel de Maxikiosco Tato/ }),
  ).toBeVisible()
  const delegateDialog = dp.getByRole("dialog")
  for (const [first, last, jersey] of [
    ["Martín", "Gómez", "4"],
    ["Lucas", "Fernández", "5"],
    ["Joaquín", "Pereyra", "7"],
  ]) {
    await dp.getByRole("button", { name: "Dar de alta jugadores" }).click()
    await delegateDialog.getByRole("tab", { name: "Persona nueva" }).click()
    await delegateDialog.getByLabel("Nombre").fill(first)
    await delegateDialog.getByLabel("Apellido").fill(last)
    await delegateDialog.getByLabel("Fecha de nacimiento").fill("1992-06-15")
    await delegateDialog.getByLabel("Número de documento").fill(newDni())
    await delegateDialog.getByLabel("Camiseta").fill(jersey)
    await delegateDialog
      .getByRole("button", { name: "Cargar y dar de alta" })
      .click()
    await expect(
      dp.getByText(`Diste de alta a ${first} ${last} en Maxikiosco Tato`),
    ).toBeVisible()
    await expect(delegateDialog).not.toBeVisible()
  }
  await expect(dp.getByText("3 jugadores activos")).toBeVisible()
  await asDelegate.context.close()

  // El administrador ve el plantel desde la pestaña Equipos.
  await page.reload()
  await page.getByRole("link", { name: "Plantel de Maxikiosco Tato" }).click()
  await expect(page.getByText("3 jugadores activos")).toBeVisible()

  // --- Formato: Fase regular, y Copa de Oro y Copa de Plata en paralelo -----------
  await page.goto(`${tournamentUrl}/formato`)
  await page.getByRole("button", { name: "Nueva fase" }).click()
  await dialog.getByLabel("Nombre").fill("Fase regular")
  await dialog.getByRole("button", { name: "Agregar" }).click()
  await expect(page.getByText("Agregaste la fase Fase regular")).toBeVisible()
  const regular = page.getByRole("region", { name: "Fase regular" })
  await regular.getByRole("button", { name: "Nuevo cuadro" }).click()
  await expect(dialog.getByText("7 de 7 elegidos")).toBeVisible()
  await dialog.getByRole("button", { name: "Agregar" }).click()
  await expect(
    page.getByText("Agregaste el cuadro Fase regular a Fase regular"),
  ).toBeVisible()

  await page.getByRole("button", { name: "Nueva fase" }).click()
  await dialog.getByLabel("Nombre").fill("Fase final")
  await dialog.getByRole("button", { name: "Agregar" }).click()
  await expect(page.getByText("Agregaste la fase Fase final")).toBeVisible()
  const final = page.getByRole("region", { name: "Fase final" })
  await final.getByRole("button", { name: "Nuevo cuadro" }).click()
  await dialog.getByLabel("Nombre").fill("Copa de Oro")
  await dialog.getByRole("radio", { name: "Eliminación" }).click()
  await dialog
    .getByRole("checkbox", { name: "Partido por el tercer puesto" })
    .click()
  await dialog.getByLabel("Hasta la posición").fill("4")
  await dialog.getByRole("button", { name: "Agregar" }).click()
  await expect(
    page.getByText("Agregaste el cuadro Copa de Oro a Fase final"),
  ).toBeVisible()
  await final.getByRole("button", { name: "Nuevo cuadro" }).click()
  await dialog.getByLabel("Nombre").fill("Copa de Plata")
  await expect(dialog.getByLabel("Desde la posición")).toHaveValue("5")
  await expect(dialog.getByLabel("Hasta la posición")).toHaveValue("7")
  await dialog.getByRole("button", { name: "Agregar" }).click()
  await expect(
    page.getByText("Agregaste el cuadro Copa de Plata a Fase final"),
  ).toBeVisible()
  await expect(final).toContainText("2 cuadros en paralelo")
  await expect(
    final
      .getByRole("list", { name: "Cupos de Copa de Oro" })
      .getByRole("listitem"),
  ).toHaveText([
    /1° de Fase regular/,
    /2° de Fase regular/,
    /3° de Fase regular/,
    /4° de Fase regular/,
  ])

  // --- Fixture: generado en los tres cuadros --------------------------------------
  await tabs.getByRole("link", { name: "Fixture" }).click()
  const groups = page.getByRole("tablist", { name: "Cuadros del torneo" })
  await page.getByRole("button", { name: "Generar fixture" }).click()
  await expect(
    page.getByText(
      "Generaste el fixture de Fase regular: 7 fechas y 21 partidos",
    ),
  ).toBeVisible()
  const rounds = page.getByRole("list", { name: "Fechas de Fase regular" })
  await expect(rounds.getByRole("article")).toHaveCount(7)
  await expect(
    page.getByText("7 fechas · 21 partidos · una fecha libre por equipo"),
  ).toBeVisible()

  await groups.getByRole("tab", { name: "Copa de Oro" }).click()
  await page.getByRole("button", { name: "Armar llave" }).click()
  await expect(page.getByText("Armaste la llave de Copa de Oro")).toBeVisible()
  const bracket = page.getByRole("list", { name: "Llave de Copa de Oro" })
  const semis = bracket.getByRole("listitem", { name: "Semifinal" })
  await expect(semis.getByRole("article", { name: "Cruce 1" })).toContainText(
    /1° de Fase regular.*4° de Fase regular/,
  )
  await expect(semis.getByRole("article", { name: "Cruce 2" })).toContainText(
    /2° de Fase regular.*3° de Fase regular/,
  )
  await expect(
    bracket.getByRole("listitem", { name: "Final", exact: true }),
  ).toContainText(/Ganador del cruce 1.*Ganador del cruce 2/)
  await expect(
    page.getByRole("region", { name: "Tercer puesto" }),
  ).toContainText(/Perdedor del cruce 1.*Perdedor del cruce 2/)

  await groups.getByRole("tab", { name: "Copa de Plata" }).click()
  await page.getByRole("button", { name: "Generar fixture" }).click()
  await expect(
    page.getByText(
      "Generaste el fixture de Copa de Plata: 3 fechas y 3 partidos",
    ),
  ).toBeVisible()

  // --- Programación de la Fecha 1 en SSD ------------------------------------------
  await groups.getByRole("tab", { name: "Fase regular" }).click()
  const first = rounds.getByRole("article", { name: "Fecha 1" })
  await first.getByRole("button", { name: "Programar fecha" }).click()
  await dialog.getByLabel("Día").fill("2026-03-07")
  await chooseOption(page, "Sede", SSD)
  await dialog.getByRole("button", { name: "Programar" }).click()
  await expect(page.getByText("Programaste la Fecha 1")).toBeVisible()
  const games = first.getByRole("list", { name: "Partidos de la Fecha 1" })
  await expect(games.getByRole("listitem")).toHaveText([
    /Sáb 7\/3 · 19:00 · Sociedad Sportiva Devoto \(SSD\)/,
    /Sáb 7\/3 · 20:30/,
    /Sáb 7\/3 · 22:00/,
  ])
  // Partidos de 77 minutos (4 × 8 + 45) cada hora y media: sin avisos.
  await expect(first.getByRole("list", { name: "Avisos" })).toHaveCount(0)

  // Árbitro y planillera en el primer partido.
  await first
    .getByRole("button", { name: /^Programar .+ vs\. .+/ })
    .first()
    .click()
  await chooseOption(page, "Planillero", "Ana Planillera")
  await dialog.getByLabel("Juan Silbato").check()
  await dialog.getByRole("button", { name: "Guardar" }).click()
  await expect(page.getByText(/Guardaste la programación de/)).toBeVisible()
  await expect(games.getByRole("listitem").first()).toContainText(
    "Árbitros: Juan Silbato · Planillero: Ana Planillera",
  )

  // Por día: los tres partidos del sábado.
  await page.getByRole("tab", { name: "Por día" }).click()
  const saturday = page.getByRole("region", {
    name: "Sábado, 7 de marzo de 2026",
  })
  await expect(saturday).toContainText("3 partidos")
  await expect(page.getByRole("region", { name: "Sin día" })).toContainText(
    "25 partidos",
  )

  // --- La planillera ve su partido en Inicio --------------------------------------
  const asScorekeeper = await signIn(browser, scorekeeper)
  const sp = asScorekeeper.page
  await sp.goto(`/${slug}/admin`)
  await expect(sp.getByRole("heading", { name: "Tus partidos" })).toBeVisible()
  const day = sp.getByRole("region", { name: "Sábado, 7 de marzo de 2026" })
  await expect(day.getByRole("listitem")).toHaveCount(1)
  await expect(day.getByRole("listitem")).toContainText("19:00")
  await expect(day.getByRole("listitem")).toContainText("Planillero")
  await asScorekeeper.context.close()
})
