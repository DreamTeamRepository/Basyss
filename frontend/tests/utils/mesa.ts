import { type APIRequestContext, expect } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "../config.ts"

const apiUrl = `${process.env.VITE_API_URL}/api/v1`

/** Un partido en juego entre dos equipos de 7 jugadores, por la API. */
export async function createGame(request: APIRequestContext) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const { access_token } = await login.json()
  const headers = { Authorization: `Bearer ${access_token}` }
  const slug = `mesa-${Math.random().toString(36).substring(2, 10)}`
  const send = async (path: string, data?: unknown, method = "post") => {
    const response = await request.fetch(`${apiUrl}${path}`, {
      method,
      headers,
      data,
    })
    expect(response.ok(), await response.text()).toBeTruthy()
    return response.json()
  }
  await send("/organizations/", { name: "Liga de la mesa", slug })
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
  const registrations = (
    await send(`${t}/registrations`, { team_ids: teamIds })
  ).data as { id: string; team: { short_name: string } }[]
  for (const registration of registrations) {
    const short = registration.team.short_name
    for (let n = 1; n <= 7; n++) {
      await send(`${t}/registrations/${registration.id}/roster/new-player`, {
        first_name: "Jugador",
        last_name: `${short}${n}`,
        birth_date: "1995-01-01",
        document_type: "dni",
        document_number: String(
          Math.floor(10_000_000 + Math.random() * 89_999_999),
        ),
        jersey_number: n,
      })
    }
  }
  const stage = await send(`${t}/stages`, { name: "Fase regular" })
  const group = await send(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: registrations.map((r) => r.id) },
  })
  await send(`${t}/groups/${group.id}/fixture/round-robin`)
  const [game] = (await send(`${t}/games`, undefined, "get")).data as {
    id: string
    home: { label: string }
  }[]
  await send(`${t}/games/${game.id}/status`, { status: "live" })
  return { slug, tournamentId: tournament.id as string, game, t, send }
}
