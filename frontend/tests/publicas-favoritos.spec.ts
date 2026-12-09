import { expect, type Page, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

test.use({ storageState: { cookies: [], origins: [] } })

/** Los pedidos a la API desde que se llama, para ver que seguir no manda nada. */
const watchApi = (page: Page) => {
  const seen: string[] = []
  page.on("request", (request) => {
    if (request.url().startsWith(apiUrl)) seen.push(request.url())
  })
  return seen
}

test("Seguir equipos y jugadores desde el dispositivo y verlos primero en el inicio (E13.5)", async ({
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
  const slug = `favoritos-${Math.random().toString(36).substring(2, 10)}`
  await send("/organizations/", { name: "Liga de favoritos", slug })
  const season = await send(`/orgs/${slug}/seasons`, { name: "2026" })
  const category = await send(`/orgs/${slug}/categories`, {
    name: "Primera",
    gender: "male",
  })
  const tournament = await send(`/orgs/${slug}/tournaments`, {
    name: "Apertura 2026",
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  const teamIds: string[] = []
  for (const [name, short_name] of [
    ["Carpinchos", "CAR"],
    ["Yacarés", "YAC"],
    ["Tatú Carreta", "TAT"],
  ]) {
    teamIds.push((await send(`/orgs/${slug}/teams`, { name, short_name })).id)
  }
  const regs = (await send(`${t}/registrations`, { team_ids: teamIds }))
    .data as { id: string; team: { id: string; name: string } }[]
  const roster: Record<string, string[]> = {}
  for (const [index, reg] of regs.entries()) {
    roster[reg.id] = []
    for (let n = 1; n <= 5; n++) {
      // En cada equipo, un menor (el 5).
      const entry = await send(
        `${t}/registrations/${reg.id}/roster/new-player`,
        {
          first_name: n === 5 ? "Benjamín" : `Jugador${n}`,
          last_name: n === 5 ? `Chico${index}` : `Equipo${index}`,
          birth_date: n === 5 ? "2012-05-01" : "1995-01-01",
          document_type: "dni",
          document_number: String(
            Math.floor(10_000_000 + Math.random() * 89_999_999),
          ),
          jersey_number: n,
        },
      )
      roster[reg.id].push(entry.id)
    }
  }
  const stage = await send(`${t}/stages`, { name: "Fase regular" })
  const group = await send(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: regs.map((r) => r.id) },
  })
  await send(`${t}/groups/${group.id}/fixture/round-robin`)
  // El primer partido se juega; los otros dos quedan programados.
  const detail = await (
    await request.get(
      `${apiUrl}/public/orgs/${slug}/tournaments/${tournament.id}`,
    )
  ).json()
  const first = detail.games[0] as {
    id: string
    home: string
    away: string
    home_team_id: string
    away_team_id: string
  }
  const homeReg = regs.find((r) => r.team.id === first.home_team_id)
  const awayReg = regs.find((r) => r.team.id === first.away_team_id)
  if (!homeReg || !awayReg) throw new Error("Sin equipos en el partido")
  const g = `${t}/games/${first.id}`
  for (const reg of [homeReg, awayReg]) {
    await send(
      `${g}/lineups/${reg.id}`,
      {
        players: roster[reg.id].map((id) => ({
          roster_entry_id: id,
          starter: true,
        })),
      },
      "put",
    )
  }
  await send(`${g}/status`, { status: "live" })
  await send(`${g}/result`, { home_score: 12, away_score: 4 }, "put")
  for (const reg of [homeReg, awayReg]) {
    const points = reg === homeReg ? 12 : 4
    await send(
      `${g}/box-score/${reg.id}`,
      {
        lines: roster[reg.id].map((id, n) => ({
          roster_entry_id: id,
          two_made: n === 0 || n === 4 ? points / 4 : 0,
          two_attempted: n === 0 || n === 4 ? points / 4 : 0,
          assists: n === 0 ? 3 : 0,
        })),
      },
      "put",
    )
  }
  await send(`${g}/status`, { status: "final" })

  const team = first.home
  const homeIndex = regs.indexOf(homeReg)
  const player = `Jugador1 Equipo${homeIndex}`
  const minor = `Benjamín C.`
  // El otro partido del equipo seguido, el próximo.
  const next = (
    detail.games as {
      home: string
      away: string
      home_team_id: string
      away_team_id: string
    }[]
  )
    .slice(1)
    .find((x) => [x.home_team_id, x.away_team_id].includes(first.home_team_id))
  if (!next) throw new Error("Sin próximo partido")
  const rival = next.home === team ? next.away : next.home

  // Sin seguir nada, el inicio está como siempre; y un dato roto en el dispositivo no
  // lo rompe.
  await page.goto(`/${slug}`)
  await page.evaluate(() =>
    window.localStorage.setItem("basyss:favoritos:v1", "{no es json"),
  )
  await page.reload()
  await expect(page.getByRole("heading", { name: "Torneos" })).toBeVisible()
  await expect(page.getByRole("region", { name: "Lo que seguís" })).toHaveCount(
    0,
  )

  // Seguir el equipo desde su página: sin ningún pedido al servidor.
  await page.goto(`/${slug}/torneos/${tournament.id}/equipos/${homeReg.id}`)
  await expect(page.getByRole("region", { name: "Plantel" })).toBeVisible()
  await page.waitForLoadState("networkidle")
  const requests = watchApi(page)
  const followTeam = page.getByRole("button", { name: `Seguir a ${team}` })
  await expect(followTeam).toHaveAttribute("aria-pressed", "false")
  await followTeam.click()
  await expect(followTeam).toHaveAttribute("aria-pressed", "true")
  await expect(followTeam).toHaveText("Siguiendo")
  await page.waitForTimeout(500)
  expect(requests).toEqual([])

  // Seguir un jugador desde su página; a un menor no se lo sigue.
  await page.getByRole("link", { name: minor }).click()
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(minor)
  await expect(page.getByRole("button", { name: /^Seguir a / })).toHaveCount(0)
  await page.goBack()
  await page.getByRole("link", { name: player }).click()
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(player)
  await page.waitForLoadState("networkidle")
  requests.length = 0
  const followPlayer = page.getByRole("button", { name: `Seguir a ${player}` })
  await followPlayer.click()
  await expect(followPlayer).toHaveAttribute("aria-pressed", "true")
  await page.waitForTimeout(500)
  expect(requests).toEqual([])

  // Al volver (recargando), el inicio muestra primero lo que se sigue.
  await page.goto(`/${slug}`)
  await page.reload()
  const following = page.getByRole("region", { name: "Lo que seguís" })
  await expect(following).toBeVisible()
  await expect(
    page.getByRole("main").getByRole("region").first(),
  ).toHaveAttribute("aria-label", "Lo que seguís")
  const teams = following.getByRole("list", { name: "Equipos que seguís" })
  await expect(
    teams.getByRole("link", { name: new RegExp(`^${team}: próximo partido`) }),
  ).toContainText(`vs. ${rival}`)
  const players = following.getByRole("list", { name: "Jugadores que seguís" })
  await expect(players.getByRole("link", { name: player })).toBeVisible()
  // El jugador lleva a su perfil de carrera por el link propio (E13.2).
  await expect(players.getByRole("link", { name: player })).toHaveAttribute(
    "href",
    /^\/j\//,
  )
  await expect(players).toContainText("Último partido:")
  await expect(players).toContainText(`vs. ${first.away} · 12-4`)
  await expect(players).toContainText("6 pts · 0 reb · 3 asist")

  // El próximo partido lleva al partido.
  await teams.getByRole("link", { name: new RegExp(`^${team}:`) }).click()
  await expect(page).toHaveURL(/\/partidos\//)

  // Dejar de seguir el equipo desde su página: el inicio ya no lo muestra.
  await page.goto(`/${slug}/torneos/${tournament.id}/equipos/${homeReg.id}`)
  const unfollow = page.getByRole("button", { name: `Seguir a ${team}` })
  await expect(unfollow).toHaveAttribute("aria-pressed", "true")
  await unfollow.click()
  await expect(unfollow).toHaveAttribute("aria-pressed", "false")
  await expect(unfollow).toHaveText("Seguir")
  await page.goto(`/${slug}`)
  await expect(following).toBeVisible()
  await expect(
    following.getByRole("list", { name: "Equipos que seguís" }),
  ).toHaveCount(0)

  // Y al jugador, desde el inicio: sin nada seguido, el bloque no está.
  await following
    .getByRole("button", { name: `Dejar de seguir a ${player}` })
    .click()
  await expect(following).toHaveCount(0)
  await page.reload()
  await expect(page.getByRole("heading", { name: "Torneos" })).toBeVisible()
  await expect(page.getByRole("region", { name: "Lo que seguís" })).toHaveCount(
    0,
  )
})
