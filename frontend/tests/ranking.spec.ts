import path from "node:path"
import { type APIRequestContext, expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`
const evidenceDir = process.env.EVIDENCE_DIR

test.use({ storageState: { cookies: [], origins: [] } })
// Arma dos ligas reales por la API (las de demo no suman al ranking), con cinco
// partidos con planilla cada una.
test.setTimeout(240_000)

const CORDOBA = "14"
const VILLA_MARIA = "14042170"
const VILLA_NUEVA = "14042180"
const CATEGORY = "Maxi +45 masculino"

const random = () => Math.random().toString(36).substring(2, 10)
const letters = () => random().replace(/\d/g, "x")
const dni = () => String(Math.floor(10_000_000 + Math.random() * 89_999_999))

type Send = (path: string, data?: unknown, method?: string) => Promise<any>

async function api(request: APIRequestContext): Promise<Send> {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const headers = {
    Authorization: `Bearer ${(await login.json()).access_token}`,
  }
  return async (path, data, method = "post") => {
    const r = await request.fetch(`${apiUrl}${path}`, { method, headers, data })
    expect(r.ok(), await r.text()).toBeTruthy()
    return r.json()
  }
}

/** Una liga real en `city` con su categoría asociada a Maxi +45 masculino, seis
 * equipos y los cinco partidos del primero con planilla: cada jugador hace siempre
 * esos dobles (su valoración es el doble). */
async function league(
  send: Send,
  rankingCategoryId: string,
  city: string,
  players: { first: string; last: string; doubles: number }[],
) {
  const slug = `ranking-${random()}`
  await send("/organizations/", { name: `Liga ${slug}`, slug })
  await send(
    `/orgs/${slug}`,
    { province_code: CORDOBA, city_code: city },
    "patch",
  )
  const season = await send(`/orgs/${slug}/seasons`, { name: "2027" })
  const category = await send(`/orgs/${slug}/categories`, {
    name: "Maxi +45",
    gender: "male",
  })
  await send(
    `/orgs/${slug}/categories/${category.id}`,
    { ranking_category_id: rankingCategoryId },
    "patch",
  )
  const tournament = await send(`/orgs/${slug}/tournaments`, {
    name: "Apertura",
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  const teamIds: string[] = []
  for (let n = 0; n < 6; n++) {
    teamIds.push(
      (
        await send(`/orgs/${slug}/teams`, {
          name: `Equipo ${n + 1} ${slug}`,
          short_name: `EQ${n + 1}`,
        })
      ).id,
    )
  }
  const regs = (await send(`${t}/registrations`, { team_ids: teamIds }))
    .data as { id: string; team: { id: string } }[]
  const mine = regs.find((r) => r.team.id === teamIds[0]) as { id: string }
  const roster: string[] = []
  for (const [n, player] of players.entries()) {
    const entry = await send(
      `${t}/registrations/${mine.id}/roster/new-player`,
      {
        first_name: player.first,
        last_name: player.last,
        birth_date: "1975-01-01",
        document_type: "dni",
        document_number: dni(),
        jersey_number: n + 1,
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
  const games = (
    (await send(`${t}/games`, undefined, "get")).data as {
      id: string
      home: { registration_id: string | null }
      away: { registration_id: string | null }
    }[]
  ).filter(
    (g) =>
      g.home.registration_id === mine.id || g.away.registration_id === mine.id,
  )
  for (const game of games) {
    const g = `${t}/games/${game.id}`
    await send(
      `${g}/lineups/${mine.id}`,
      { players: roster.map((id) => ({ roster_entry_id: id, starter: true })) },
      "put",
    )
    await send(`${g}/status`, { status: "live" })
    await send(`${g}/result`, { home_score: 80, away_score: 70 }, "put")
    await send(`${g}/status`, { status: "final" })
    await send(
      `${g}/box-score/${mine.id}`,
      {
        lines: roster.map((id, n) => ({
          roster_entry_id: id,
          two_made: players[n].doubles,
          two_attempted: players[n].doubles,
        })),
      },
      "put",
    )
  }
  return { slug, games: games.length }
}

test("El ranking por ciudad y por provincia, y el lugar en el perfil (E13.3)", async ({
  page,
  request,
}) => {
  const send = await api(request)
  const catalog = (await send("/ranking-categories", undefined, "get"))
    .data as { id: string; name: string; gender: string }[]
  const maxi = catalog.find(
    (c) => c.name === "Maxi +45" && c.gender === "male",
  ) as { id: string }
  const last = `Rk${letters()}`
  const name = (first: string) => `${first} ${last}`
  const villaMaria = await league(send, maxi.id, VILLA_MARIA, [
    { first: "Ana", last, doubles: 14 },
    { first: "Bruno", last, doubles: 11 },
    { first: "Ceci", last, doubles: 8 },
    { first: "Dani", last, doubles: 5 },
    { first: "Eze", last, doubles: 2 },
  ])
  expect(villaMaria.games).toBe(5)
  await league(send, maxi.id, VILLA_NUEVA, [
    { first: "Gabi", last, doubles: 12 },
    { first: "Hugo", last, doubles: 9 },
    { first: "Iván", last, doubles: 6 },
    { first: "Juan", last, doubles: 3 },
    { first: "Kevin", last, doubles: 1 },
  ])

  // Se elige la categoría y la ciudad en los selectores.
  await page.goto("/ranking")
  await expect(
    page.getByRole("heading", { name: "Ranking", exact: true }),
  ).toBeVisible()
  await page.getByRole("combobox", { name: "Categoría" }).click()
  await page.getByRole("option", { name: CATEGORY }).click()
  await page.getByRole("combobox", { name: "Ciudad" }).click()
  await page.getByRole("option", { name: "Villa María · Córdoba" }).click()
  await expect(page).toHaveURL(
    new RegExp(`categoria=${maxi.id}&ciudad=${VILLA_MARIA}`),
  )
  const table = page.getByRole("table", {
    name: `Ranking ${CATEGORY} · Villa María`,
  })
  await expect(table).toBeVisible()
  const ours = async () =>
    (await table.getByRole("link").allTextContents()).filter((n) =>
      n.endsWith(last),
    )
  // En la ciudad, solo los de Villa María, por valoración promedio.
  await expect
    .poll(ours)
    .toEqual(["Ana", "Bruno", "Ceci", "Dani", "Eze"].map(name))
  const ana = table.getByRole("row").filter({ hasText: name("Ana") })
  await expect(ana).toContainText("28,0")

  if (evidenceDir) {
    await page.screenshot({
      path: path.join(evidenceDir, "ranking-ciudad-computadora.png"),
      fullPage: true,
    })
  }

  // En la provincia (Córdoba) se suman los de Villa Nueva.
  await page.getByRole("button", { name: "Provincia" }).click()
  await expect(page).toHaveURL(new RegExp(`provincia=${CORDOBA}`))
  await expect(page.getByRole("combobox", { name: "Provincia" })).toContainText(
    "Córdoba",
  )
  const province = page.getByRole("table", {
    name: `Ranking ${CATEGORY} · Córdoba`,
  })
  await expect
    .poll(async () =>
      (await province.getByRole("link").allTextContents()).filter((n) =>
        n.endsWith(last),
      ),
    )
    .toEqual(
      [
        "Ana",
        "Gabi",
        "Bruno",
        "Hugo",
        "Ceci",
        "Iván",
        "Dani",
        "Juan",
        "Eze",
        "Kevin",
      ].map(name),
    )
  const anaPosition = (
    await province
      .getByRole("row")
      .filter({ hasText: name("Ana") })
      .getByRole("cell")
      .first()
      .textContent()
  )?.trim()

  if (evidenceDir) {
    await page.setViewportSize({ width: 390, height: 844 })
    await page.screenshot({
      path: path.join(evidenceDir, "ranking-provincia-celular.png"),
      fullPage: true,
    })
    await page.setViewportSize({ width: 1280, height: 800 })
  }

  // Desde el ranking, al perfil de carrera por el link propio: su lugar en la ciudad y
  // en la provincia.
  await province.getByRole("link", { name: name("Ana") }).click()
  await expect(page).toHaveURL(/\/j\/ana-/)
  const ranking = page.getByRole("region", { name: /^Ranking/ })
  await expect(ranking).toContainText(
    /\d+° en Villa María · Maxi \+45 masculino/,
  )
  await expect(ranking).toContainText(
    `${anaPosition}° en Córdoba · Maxi +45 masculino`,
  )
  if (evidenceDir) {
    await ranking.scrollIntoViewIfNeeded()
    await page.screenshot({
      path: path.join(evidenceDir, "perfil-ranking-computadora.png"),
      fullPage: true,
    })
  }

  // Cada lugar lleva a ese ranking.
  await ranking
    .getByRole("link", { name: /en Villa María · Maxi \+45 masculino/ })
    .click()
  await expect(page).toHaveURL(
    new RegExp(`categoria=${maxi.id}&ciudad=${VILLA_MARIA}`),
  )
  await expect(table).toBeVisible()
})
