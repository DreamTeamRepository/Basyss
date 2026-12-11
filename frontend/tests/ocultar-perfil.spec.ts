import path from "node:path"
import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"
import { waitForEmailHtml } from "./utils/mailpit.ts"
import { randomEmail, randomPassword } from "./utils/random.ts"
import { logInUser } from "./utils/user.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`
const evidenceDir = process.env.EVIDENCE_DIR

test.use({ storageState: { cookies: [], origins: [] } })
// Arma la liga por la API, con un partido con planilla.
test.setTimeout(120_000)

const random = () => Math.random().toString(36).substring(2, 10)
const dni = () => String(Math.floor(10_000_000 + Math.random() * 89_999_999))

async function api(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const headers = {
    Authorization: `Bearer ${(await login.json()).access_token}`,
  }
  return async (path: string, data?: unknown, method = "post") => {
    const r = await request.fetch(`${apiUrl}${path}`, { method, headers, data })
    expect(r.ok(), await r.text()).toBeTruthy()
    return r.json()
  }
}

/** Una liga con dos equipos y un partido jugado con planilla, donde `player` juega con
 * la 23 y hace 18 puntos. */
async function league(
  send: Awaited<ReturnType<typeof api>>,
  player: { first: string; last: string },
) {
  const slug = `oculto-${random()}`
  await send("/organizations/", { name: `Liga ${slug}`, slug })
  const season = await send(`/orgs/${slug}/seasons`, { name: "2027" })
  const category = await send(`/orgs/${slug}/categories`, {
    name: "Primera",
    gender: "male",
  })
  const tournament = await send(`/orgs/${slug}/tournaments`, {
    name: "Apertura",
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  const teamIds = []
  for (const [team, short] of [
    ["Maxikiosco Tato", "MKT"],
    ["Tiro y Gimnasia", "TYG"],
  ]) {
    teamIds.push(
      (await send(`/orgs/${slug}/teams`, { name: team, short_name: short })).id,
    )
  }
  const regs = (await send(`${t}/registrations`, { team_ids: teamIds }))
    .data as { id: string; team: { id: string } }[]
  const mine = regs.find((r) => r.team.id === teamIds[0]) as { id: string }
  const roster: { id: string; person_id: string }[] = []
  for (let n = 0; n < 5; n++) {
    roster.push(
      await send(`${t}/registrations/${mine.id}/roster/new-player`, {
        first_name: n === 0 ? player.first : "Jugador",
        last_name: n === 0 ? player.last : `MKT${n}`,
        birth_date: "1990-01-01",
        document_type: "dni",
        document_number: dni(),
        jersey_number: n === 0 ? 23 : n + 60,
      }),
    )
  }
  const stage = await send(`${t}/stages`, { name: "Fase regular" })
  const group = await send(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: regs.map((r) => r.id) },
  })
  await send(`${t}/groups/${group.id}/fixture/round-robin`)
  const [game] = (await send(`${t}/games`, undefined, "get")).data as {
    id: string
    home: { registration_id: string | null }
  }[]
  const g = `${t}/games/${game.id}`
  await send(
    `${g}/lineups/${mine.id}`,
    {
      players: roster.map((e) => ({ roster_entry_id: e.id, starter: true })),
    },
    "put",
  )
  await send(`${g}/status`, { status: "live" })
  const home = game.home.registration_id === mine.id
  await send(
    `${g}/result`,
    { home_score: home ? 26 : 10, away_score: home ? 10 : 26 },
    "put",
  )
  await send(`${g}/status`, { status: "final" })
  await send(
    `${g}/box-score/${mine.id}`,
    {
      lines: roster.map((e, n) => ({
        roster_entry_id: e.id,
        two_made: n === 0 ? 9 : 1,
        two_attempted: n === 0 ? 12 : 2,
      })),
    },
    "put",
  )
  return {
    slug,
    tournamentId: tournament.id as string,
    gameId: game.id,
    personId: roster[0].person_id,
  }
}

test("Quien reclamó su persona oculta su perfil de carrera y lo vuelve a mostrar (E13.4)", async ({
  page,
  request,
}) => {
  const send = await api(request)
  const last = `Bergese${random().replace(/\d/g, "")}`
  const name = `Diego ${last}`
  const { slug, tournamentId, gameId, personId } = await league(send, {
    first: "Diego",
    last,
  })
  const link = `diego-${last.toLowerCase()}`

  // La persona reclama su perfil por invitación (E2.7).
  const email = randomEmail()
  const password = randomPassword()
  await send(`/orgs/${slug}/people/${personId}/claim-invitation`, { email })
  const html = await waitForEmailHtml({ request, query: `to:${email}` })
  const token = html.match(/invitacion\?token=([^"&]+)/)?.[1]
  expect(token).toBeDefined()
  const accepted = await request.post(`${apiUrl}/invitations/${token}/accept`, {
    data: { full_name: name, password },
  })
  expect(accepted.ok(), await accepted.text()).toBeTruthy()

  // Alguien lo sigue desde su página en el torneo (E13.5).
  const playerPage = `/${slug}/torneos/${tournamentId}/jugadores/${personId}`
  await page.goto(playerPage)
  await page.getByRole("button", { name: `Seguir a ${name}` }).click()

  // En "Mi perfil de jugador", su link propio y la explicación.
  await logInUser(page, email, password)
  await page.goto("/settings")
  await page.getByRole("tab", { name: "Mi perfil de jugador" }).click()
  const section = page.getByRole("region", { name: "Perfil de carrera" })
  await expect(
    section.getByRole("link", { name: new RegExp(`/j/${link}$`) }),
  ).toBeVisible()
  await expect(section).toContainText("Si lo ocultás, no se ven")
  await expect(section).toContainText("Las planillas de los partidos")
  if (evidenceDir) {
    await page.screenshot({
      path: path.join(evidenceDir, "mi-persona-visible.png"),
      fullPage: true,
    })
  }

  await section
    .getByRole("button", { name: "Ocultar mi perfil de carrera" })
    .click()
  await expect(section).toContainText("Tu perfil de carrera está oculto.")
  await expect(
    section.getByRole("button", { name: "Volver a mostrar" }),
  ).toBeVisible()
  await expect(section.getByRole("link")).toHaveCount(0)
  await expect(section).toContainText(`/j/${link}`)
  if (evidenceDir) {
    // Sin el aviso encima.
    await expect(page.getByText("Ocultaste tu perfil de carrera")).toBeHidden({
      timeout: 15_000,
    })
    await page.screenshot({
      path: path.join(evidenceDir, "mi-persona-oculto.png"),
      fullPage: true,
    })
    await page.setViewportSize({ width: 390, height: 844 })
    await page.screenshot({
      path: path.join(evidenceDir, "mi-persona-oculto-celular.png"),
      fullPage: true,
    })
    await page.setViewportSize({ width: 1280, height: 720 })
  }

  // Oculto: su link propio y su página en el torneo no están.
  await page.goto(`/j/${link}`)
  await expect(
    page.getByRole("heading", { name: "No encontramos este perfil" }),
  ).toBeVisible()
  await page.goto(playerPage)
  await expect(
    page.getByText("No hay una página de este jugador en el torneo."),
  ).toBeVisible()
  // La planilla del partido sigue con su nombre y sus puntos, sin link.
  await page.goto(`/${slug}/torneos/${tournamentId}/partidos/${gameId}`)
  const row = page.getByRole("row", { name: new RegExp(name) })
  await expect(row).toBeVisible()
  await expect(row).toContainText("18")
  await expect(page.getByRole("link", { name })).toHaveCount(0)
  await expect(
    page.getByRole("link", { name: "Jugador MKT1" }).first(),
  ).toBeVisible()
  if (evidenceDir) {
    await page.screenshot({
      path: path.join(evidenceDir, "planilla-oculto.png"),
      fullPage: true,
    })
  }
  // "Lo que seguís" no se rompe: el nombre, sin link, y se lo puede dejar de seguir.
  await page.goto(`/${slug}`)
  const players = page
    .getByRole("region", { name: "Lo que seguís" })
    .getByRole("list", { name: "Jugadores que seguís" })
  await expect(players).toContainText(name)
  await expect(players).toContainText("Su perfil no está disponible")
  await expect(players.getByRole("link")).toHaveCount(0)
  if (evidenceDir) {
    await page.screenshot({
      path: path.join(evidenceDir, "lo-que-seguis-oculto.png"),
      fullPage: true,
    })
  }

  // Volver a mostrar: todo vuelve.
  await page.goto("/settings")
  await page.getByRole("tab", { name: "Mi perfil de jugador" }).click()
  await section.getByRole("button", { name: "Volver a mostrar" }).click()
  await expect(
    section.getByRole("button", { name: "Ocultar mi perfil de carrera" }),
  ).toBeVisible()
  await section.getByRole("link", { name: new RegExp(`/j/${link}$`) }).click()
  await expect(page).toHaveURL(new RegExp(`/j/${link}$`))
  await expect(page.getByRole("heading", { level: 1 })).toContainText(last)
  await page.goto(`/${slug}/torneos/${tournamentId}/partidos/${gameId}`)
  // Su nombre en la planilla vuelve a llevar a su página (y vuelven sus logros).
  await expect(page.getByRole("link", { name, exact: true })).toBeVisible()
  await expect(
    page.getByRole("link", { name: `MVP del partido: ${name}` }),
  ).toBeVisible()
})
