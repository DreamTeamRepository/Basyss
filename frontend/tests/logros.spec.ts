import path from "node:path"
import { expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`
const evidenceDir = process.env.EVIDENCE_DIR

test.use({ storageState: { cookies: [], origins: [] } })
// Arma su liga por la API: cuatro partidos con planilla.
test.setTimeout(120_000)

/** "2027-03-01T21:00:00": un día a partir de mañana (el plantel se carga hoy). */
const day = (offset: number) => {
  const date = new Date(Date.now() + (offset + 1) * 86_400_000)
  return `${date.toISOString().slice(0, 10)}T21:00:00`
}

test("El logro aparece en el partido y en el jugador (E12.1)", async ({
  page,
  request,
}) => {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const headers = {
    Authorization: `Bearer ${(await login.json()).access_token}`,
  }
  const send = async (path: string, data?: unknown, method = "post") => {
    const r = await request.fetch(`${apiUrl}${path}`, { method, headers, data })
    expect(r.ok(), await r.text()).toBeTruthy()
    return r.json()
  }
  const slug = `logros-${Math.random().toString(36).substring(2, 10)}`
  await send("/organizations/", { name: "Liga de logros", slug })
  const season = await send(`/orgs/${slug}/seasons`, { name: "2027" })
  const category = await send(`/orgs/${slug}/categories`, {
    name: "Primera",
    gender: "male",
  })
  const tournament = await send(`/orgs/${slug}/tournaments`, {
    name: "Apertura 2027",
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  const teamIds = []
  for (const [name, short] of [
    ["Maxikiosco Tato", "MKT"],
    ["Tiro y Gimnasia", "TyG"],
    ["Balcap", "BAL"],
  ]) {
    teamIds.push(
      (await send(`/orgs/${slug}/teams`, { name, short_name: short })).id,
    )
  }
  const regs = (await send(`${t}/registrations`, { team_ids: teamIds }))
    .data as { id: string; team: { id: string } }[]
  const mkt = regs.find((r) => r.team.id === teamIds[0]) as { id: string }
  const roster: string[] = []
  for (let n = 1; n <= 5; n++) {
    const entry = await send(`${t}/registrations/${mkt.id}/roster/new-player`, {
      first_name: n === 1 ? "Lucas" : "Jugador",
      last_name: n === 1 ? "Ferreyra" : `MKT${n}`,
      birth_date: "1995-01-01",
      document_type: "dni",
      document_number: String(
        Math.floor(10_000_000 + Math.random() * 89_999_999),
      ),
      jersey_number: n,
    })
    roster.push(entry.id)
  }
  const stage = await send(`${t}/stages`, { name: "Fase regular" })
  const group = await send(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    legs: 2,
    slots: { registration_ids: regs.map((r) => r.id) },
  })
  await send(`${t}/groups/${group.id}/fixture/round-robin`)
  const games = (
    (await send(`${t}/games`, undefined, "get")).data as {
      id: string
      home: { registration_id: string | null }
      away: { registration_id: string | null }
    }[]
  ).filter((g) =>
    [g.home.registration_id, g.away.registration_id].includes(mkt.id),
  )
  expect(games).toHaveLength(4)

  // Los puntos de Lucas Ferreyra en sus cuatro partidos: el primero con doble-doble y
  // el último, su récord personal.
  const lines = [
    { points: 12, rebounds: 10 },
    { points: 14, rebounds: 2 },
    { points: 16, rebounds: 2 },
    { points: 31, rebounds: 2 },
  ]
  for (const [index, game] of games.entries()) {
    const g = `${t}/games/${game.id}`
    await send(g, { scheduled_at: day(index * 7) }, "patch")
    await send(
      `${g}/lineups/${mkt.id}`,
      {
        players: roster.map((id) => ({ roster_entry_id: id, starter: true })),
      },
      "put",
    )
    await send(`${g}/status`, { status: "live" })
    const home = game.home.registration_id === mkt.id
    const own = lines[index].points
    // Los otros cuatro hacen 2 puntos cada uno.
    const score = own + 8
    await send(
      `${g}/result`,
      { home_score: home ? score : 10, away_score: home ? 10 : score },
      "put",
    )
    await send(`${g}/status`, { status: "final" })
    await send(
      `${g}/box-score/${mkt.id}`,
      {
        lines: [
          {
            roster_entry_id: roster[0],
            two_made: Math.floor(own / 2),
            two_attempted: Math.floor(own / 2),
            free_made: own % 2,
            free_attempted: own % 2,
            defensive_rebounds: lines[index].rebounds,
          },
          // Los otros cuatro completan el equipo ideal de la fecha (sin récords: no
          // llegan a los mínimos).
          ...roster.slice(1).map((id) => ({
            roster_entry_id: id,
            two_made: 1,
            two_attempted: 1,
            defensive_rebounds: 1,
          })),
        ],
      },
      "put",
    )
  }

  // El partido del récord: un renglón por logro, del más importante al menos (#263).
  // Los récords de Lucas Ferreyra (puntos y valoración) van juntos y al final: con los
  // premios, la racha y el equipo ideal son nueve renglones, y se ven los primeros
  // seis.
  await page.goto(`/${slug}/torneos/${tournament.id}/partidos/${games[3].id}`)
  const logros = page.getByRole("region", { name: "Logros del partido" })
  await expect(logros).toBeVisible()
  await expect(logros.getByRole("listitem")).toHaveCount(6)
  await expect(logros.getByRole("listitem").first()).toContainText(
    "MVP de la fecha: Lucas Ferreyra (por 4.ª vez)",
  )
  const records = logros.getByRole("link", {
    name: "Récords personales de Lucas Ferreyra: 31 puntos y 33 de valoración",
  })
  await expect(records).toHaveCount(0)
  const more = logros.getByRole("button", { name: "Ver los 9 logros" })
  await expect(more).toHaveAttribute("aria-expanded", "false")
  await more.click()
  const less = logros.getByRole("button", { name: "Ver menos logros" })
  await expect(less).toHaveAttribute("aria-expanded", "true")
  await expect(logros.getByRole("listitem")).toHaveCount(9)
  await expect(records).toBeVisible()
  await expect(logros).not.toContainText("Récord personal de")
  // Cada récord del renglón sigue teniendo su placa.
  for (const record of ["31 puntos", "33 de valoración"])
    await expect(
      logros.getByRole("button", {
        name: `Compartir placa: Récord personal de Lucas Ferreyra: ${record}`,
      }),
    ).toBeVisible()
  if (evidenceDir)
    await page.screenshot({
      path: path.join(evidenceDir, "partido-record.png"),
      fullPage: true,
    })

  // El primer partido: el primer doble-doble.
  await page.goto(`/${slug}/torneos/${tournament.id}/partidos/${games[0].id}`)
  await expect(
    page
      .getByRole("region", { name: "Logros del partido" })
      .getByText(
        "Primer doble-doble de Lucas Ferreyra: 12 puntos y 10 rebotes",
      ),
  ).toBeVisible()
  // Un partido sin récords: solo los premios (E12.3), con cuántas veces van.
  await page.goto(`/${slug}/torneos/${tournament.id}/partidos/${games[1].id}`)
  await expect(page.getByRole("region", { name: "Resultado" })).toBeVisible()
  const premios = page.getByRole("region", { name: "Logros del partido" })
  await expect(
    premios.getByText("MVP del partido: Lucas Ferreyra (por 2.ª vez)"),
  ).toBeVisible()
  await expect(premios).not.toContainText("Récord")

  // El jugador: las tarjetas de sus logros, y desde una se va al partido.
  await page.goto(`/${slug}/torneos/${tournament.id}/partidos/${games[3].id}`)
  await page.getByRole("button", { name: "Ver los 9 logros" }).click()
  await records.click()
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Lucas Ferreyra",
  )
  const cards = page.getByRole("region", { name: "Logros" })
  await expect(cards).toContainText("Récord personal de puntos")
  await expect(cards).toContainText("31 puntos · antes, 16")
  await expect(cards).toContainText("Primer doble-doble")
  if (evidenceDir) {
    await page.screenshot({
      path: path.join(evidenceDir, "jugador-logros.png"),
      fullPage: true,
    })
    await page.setViewportSize({ width: 390, height: 844 })
    await page.screenshot({
      path: path.join(evidenceDir, "jugador-logros-celular.png"),
      fullPage: true,
    })
    await page.setViewportSize({ width: 1280, height: 720 })
  }
  await cards.getByRole("link", { name: /Primer doble-doble/ }).click()
  await expect(page).toHaveURL(new RegExp(`/partidos/${games[0].id}$`))
})
