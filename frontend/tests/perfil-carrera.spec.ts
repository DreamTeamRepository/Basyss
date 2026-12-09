import path from "node:path"
import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`
const evidenceDir = process.env.EVIDENCE_DIR

test.use({ storageState: { cookies: [], origins: [] } })
// Arma dos ligas por la API, con un partido con planilla en cada una.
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

/** Una liga con dos equipos y un partido jugado con planilla, donde la persona del
 * documento `document` juega con la camiseta `jersey` y hace `points` puntos. */
async function league(
  send: Awaited<ReturnType<typeof api>>,
  name: string,
  player: { first: string; last: string; document: string },
  jersey: number,
  points: number,
) {
  const slug = `perfil-${random()}`
  await send("/organizations/", { name: `${name} ${slug}`, slug })
  const season = await send(`/orgs/${slug}/seasons`, { name: "2027" })
  const category = await send(`/orgs/${slug}/categories`, {
    name: "Primera",
    gender: "male",
  })
  const tournament = await send(`/orgs/${slug}/tournaments`, {
    name: `Apertura ${name}`,
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  const teamIds = []
  for (const [team, short] of [
    [`Maxikiosco ${name}`, "MKT"],
    [`Tiro ${name}`, "TYG"],
  ]) {
    teamIds.push(
      (await send(`/orgs/${slug}/teams`, { name: team, short_name: short })).id,
    )
  }
  const regs = (await send(`${t}/registrations`, { team_ids: teamIds }))
    .data as { id: string; team: { id: string } }[]
  const mine = regs.find((r) => r.team.id === teamIds[0]) as { id: string }
  const roster: string[] = []
  for (let n = 0; n < 5; n++) {
    const entry = await send(
      `${t}/registrations/${mine.id}/roster/new-player`,
      {
        first_name: n === 0 ? player.first : "Jugador",
        last_name: n === 0 ? player.last : `MKT${n}`,
        birth_date: "1990-01-01",
        document_type: "dni",
        document_number: n === 0 ? player.document : dni(),
        jersey_number: n === 0 ? jersey : n + 60,
      },
    )
    roster.push(entry.id)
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
    { players: roster.map((id) => ({ roster_entry_id: id, starter: true })) },
    "put",
  )
  await send(`${g}/status`, { status: "live" })
  const home = game.home.registration_id === mine.id
  const score = points + 8
  await send(
    `${g}/result`,
    { home_score: home ? score : 10, away_score: home ? 10 : score },
    "put",
  )
  await send(`${g}/status`, { status: "final" })
  await send(
    `${g}/box-score/${mine.id}`,
    {
      lines: [
        {
          roster_entry_id: roster[0],
          two_made: Math.floor(points / 2),
          two_attempted: Math.floor(points / 2) + 3,
          free_made: points % 2,
          free_attempted: points % 2,
          defensive_rebounds: 6,
          assists: 4,
        },
        ...roster.slice(1).map((id) => ({
          roster_entry_id: id,
          two_made: 1,
          two_attempted: 2,
        })),
      ],
    },
    "put",
  )
  return { slug, name: `${name} ${slug}`, tournament }
}

test("El perfil de carrera por su link propio suma las dos ligas (E13.2)", async ({
  page,
  request,
}) => {
  const send = await api(request)
  const last = `Bergese${random().replace(/\d/g, "")}`
  const player = { first: "Diego", last, document: dni() }
  const first = await league(send, "Villa", player, 23, 18)
  const second = await league(send, "Nueva", player, 9, 11)
  const link = `diego-${last.toLowerCase()}`

  // Desde la página del jugador en el torneo, "Ver su carrera" lleva a su perfil.
  const people = await send(
    `/orgs/${first.slug}/people?q=${last}`,
    undefined,
    "get",
  )
  const personId = people.data[0].person_id
  await page.goto(
    `/${first.slug}/torneos/${first.tournament.id}/jugadores/${personId}`,
  )
  await page.getByRole("link", { name: "Ver su carrera" }).click()
  await expect(page).toHaveURL(new RegExp(`/j/${link}$`))
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Diego")
  await expect(page.getByRole("heading", { level: 1 })).toContainText(last)

  // La carrera, en las dos ligas.
  const career = page.getByRole("region", { name: "Carrera" })
  await expect(
    career.getByRole("link", { name: "Apertura Villa" }),
  ).toBeVisible()
  await expect(
    career.getByRole("link", { name: "Apertura Nueva" }),
  ).toBeVisible()
  await expect(career).toContainText(first.name)
  await expect(career).toContainText(second.name)
  await expect(page.getByText("2 ligas")).toBeVisible()
  // Partido a partido, los dos.
  const games = page.getByRole("region", { name: "Partido a partido" })
  await expect(games.getByRole("row")).toHaveCount(3)
  // Una liga real: sin el aviso de datos de ejemplo.
  await expect(page.getByText("Datos de ejemplo")).toHaveCount(0)

  if (evidenceDir) {
    await page.screenshot({
      path: path.join(evidenceDir, "perfil-computadora.png"),
      fullPage: true,
    })
    await page.setViewportSize({ width: 390, height: 844 })
    await page.screenshot({
      path: path.join(evidenceDir, "perfil-celular.png"),
      fullPage: true,
    })
  }

  // Entrando directo por el link.
  await page.goto(`/j/${link}`)
  await expect(page.getByRole("heading", { level: 1 })).toContainText(last)

  // Un link que no existe.
  await page.goto("/j/no-existe-este-perfil")
  await expect(
    page.getByRole("heading", { name: "No encontramos este perfil" }),
  ).toBeVisible()
})
