import { expect, test } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "./config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

test.use({ storageState: { cookies: [], origins: [] } })

test("Planilla, equipo y jugador públicos, con un menor con nombre e inicial (E6.6)", async ({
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
  const slug = `equipo-${Math.random().toString(36).substring(2, 10)}`
  await send("/organizations/", { name: "Liga de equipos", slug })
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
  const teamIds = [
    (await send(`/orgs/${slug}/teams`, { name: "Locales", short_name: "LOC" }))
      .id,
    (await send(`/orgs/${slug}/teams`, { name: "Visita", short_name: "VIS" }))
      .id,
  ]
  const regs = (await send(`${t}/registrations`, { team_ids: teamIds }))
    .data as { id: string }[]
  const roster: Record<string, string[]> = {}
  for (const [index, reg] of regs.entries()) {
    roster[reg.id] = []
    for (let n = 1; n <= 5; n++) {
      const entry = await send(
        `${t}/registrations/${reg.id}/roster/new-player`,
        {
          first_name: n === 1 && index === 0 ? "Tomás" : "Jugador",
          last_name: n === 1 && index === 0 ? "Pequeño" : `E${index + 1}N${n}`,
          birth_date: n === 1 && index === 0 ? "2012-05-01" : "1995-01-01",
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
  const [game] = (await send(`${t}/games`, undefined, "get")).data as {
    id: string
  }[]
  const g = `${t}/games/${game.id}`
  for (const reg of regs) {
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
  await send(`${g}/result`, { home_score: 10, away_score: 4 }, "put")
  for (const [index, reg] of regs.entries()) {
    const points = index === 0 ? 10 : 4
    await send(
      `${g}/box-score/${reg.id}`,
      {
        lines: roster[reg.id].map((id, n) => ({
          roster_entry_id: id,
          two_made: n === 0 ? points / 2 : 0,
          two_attempted: n === 0 ? points / 2 : 0,
        })),
      },
      "put",
    )
  }
  await send(`${g}/status`, { status: "final" })
  await send(`${g}/status`, { status: "closed" })

  // El partido público: la planilla, con el menor con nombre e inicial.
  await page.goto(`/${slug}/torneos/${tournament.id}/partidos/${game.id}`)
  const planilla = page.getByRole("region", { name: /^Planilla de / }).first()
  await expect(planilla).toBeVisible()
  await expect(page.getByText("Tomás P.").first()).toBeVisible()
  await expect(page.getByText("Pequeño")).toHaveCount(0)

  // El equipo: plantel y partidos.
  await planilla.getByRole("heading").getByRole("link").click()
  await expect(page.getByRole("region", { name: "Plantel" })).toBeVisible()
  await expect(
    page.getByRole("region", { name: "Partidos del equipo" }),
  ).toContainText("10 a 4")

  // El jugador: estadísticas y la valoración explicada.
  await page.getByRole("link", { name: "Jugador E1N2" }).click()
  await expect(page.getByRole("heading", { level: 1 })).toContainText(
    "Jugador E1N2",
  )
  await expect(page.getByText(/Valoración FIBA/)).toBeVisible()
})
