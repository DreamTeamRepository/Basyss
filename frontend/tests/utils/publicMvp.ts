import { type APIRequestContext, expect } from "@playwright/test"
import { firstSuperuser, firstSuperuserPassword } from "../config.ts"

// E12.6: una liga por la API con un partido terminado y con planilla, para votar el MVP
// del público. Lo usan `mvp-publico.spec.ts` y `placa-mvp-publico.spec.ts`.

export const apiUrl = `${process.env.VITE_API_URL}/api/v1`

type Player = {
  first: string
  last: string
  birth: string
  jersey: number
  two: number
  free?: number
  reb?: number
  ast?: number
}

const adult = "1995-01-01"

/** Maxikiosco Tato (con colores) le gana a Tiro y Gimnasia. Lucas Ferreyra (23) es el
 * de más valoración; en Tiro y Gimnasia juega una menor, Juana Chiquita (8). */
const ROSTERS: Record<string, Player[]> = {
  MKT: [
    {
      first: "Lucas",
      last: "Ferreyra",
      birth: adult,
      jersey: 23,
      two: 15,
      free: 1,
      reb: 12,
      ast: 5,
    },
    { first: "Franco", last: "Ortiz", birth: adult, jersey: 7, two: 4, ast: 3 },
    { first: "Jugador", last: "MKT3", birth: adult, jersey: 3, two: 3 },
    { first: "Jugador", last: "MKT4", birth: adult, jersey: 4, two: 2 },
    { first: "Jugador", last: "MKT5", birth: adult, jersey: 5, two: 1 },
  ],
  TyG: [
    {
      first: "Nicolás",
      last: "Barrera",
      birth: adult,
      jersey: 9,
      two: 12,
      reb: 4,
    },
    { first: "Jugador", last: "TyG2", birth: adult, jersey: 12, two: 3 },
    { first: "Jugador", last: "TyG3", birth: adult, jersey: 13, two: 2 },
    { first: "Jugador", last: "TyG4", birth: adult, jersey: 14, two: 1 },
    {
      first: "Juana",
      last: "Chiquita",
      birth: "2013-03-01",
      jersey: 8,
      two: 0,
    },
  ],
}

const points = (players: Player[]) =>
  players.reduce((sum, p) => sum + 2 * p.two + (p.free ?? 0), 0)

export type PublicMvpGame = Awaited<ReturnType<typeof createPublicMvpGame>>

/** `detailed: false` deja el partido de solo resultado (sin planilla). */
export async function createPublicMvpGame(
  request: APIRequestContext,
  { detailed = true }: { detailed?: boolean } = {},
) {
  const login = await request.post(`${apiUrl}/login/access-token`, {
    form: { username: firstSuperuser, password: firstSuperuserPassword },
  })
  const headers = {
    Authorization: `Bearer ${(await login.json()).access_token}`,
  }
  const send = async (url: string, data?: unknown, method = "post") => {
    const r = await request.fetch(`${apiUrl}${url}`, { method, headers, data })
    expect(r.ok(), await r.text()).toBeTruthy()
    return r.status() === 204 ? null : r.json()
  }
  const slug = `mvp-publico-${Math.random().toString(36).substring(2, 10)}`
  await send("/organizations/", { name: "Liga del público", slug })
  const season = await send(`/orgs/${slug}/seasons`, { name: "2026" })
  const category = await send(`/orgs/${slug}/categories`, {
    name: "Primera",
    gender: "male",
  })
  const tournament = await send(`/orgs/${slug}/tournaments`, {
    name: "Liga Empresarial · Clausura 2026",
    season_id: season.id,
    category_id: category.id,
  })
  const t = `/orgs/${slug}/tournaments/${tournament.id}`
  await send(`${t}/sponsor`, { name: "Lácteos del Pueblo" }, "put")
  const teams: Record<string, string> = {}
  for (const [name, short] of [
    ["Maxikiosco Tato", "MKT"],
    ["Tiro y Gimnasia", "TyG"],
  ]) {
    teams[short] = (
      await send(`/orgs/${slug}/teams`, { name, short_name: short })
    ).id
  }
  await send(
    `/orgs/${slug}/teams/${teams.MKT}/brand`,
    { primary_color: "#C8102E", secondary_color: "#FACC15" },
    "patch",
  )
  const regs = (
    await send(`${t}/registrations`, { team_ids: Object.values(teams) })
  ).data as { id: string; team: { id: string } }[]
  const reg = (short: string) =>
    regs.find((r) => r.team.id === teams[short])?.id as string
  const stage = await send(`${t}/stages`, { name: "Fase regular" })
  const group = await send(`${t}/stages/${stage.id}/groups`, {
    name: "Fase regular",
    format: "round_robin",
    slots: { registration_ids: regs.map((r) => r.id) },
  })
  await send(`${t}/groups/${group.id}/fixture/round-robin`)
  const [game] = (await send(`${t}/games`, undefined, "get")).data as {
    id: string
    home: { registration_id: string }
    away: { registration_id: string }
  }[]
  const g = `${t}/games/${game.id}`

  const people: Record<string, string> = {}
  const lines: Record<string, unknown[]> = {}
  for (const short of ["MKT", "TyG"]) {
    const id = reg(short)
    const entries = []
    lines[id] = []
    for (const p of ROSTERS[short]) {
      const entry = await send(`${t}/registrations/${id}/roster/new-player`, {
        first_name: p.first,
        last_name: p.last,
        birth_date: p.birth,
        document_type: "dni",
        document_number: String(
          Math.floor(10_000_000 + Math.random() * 89_999_999),
        ),
        jersey_number: p.jersey,
      })
      entries.push(entry)
      people[`${p.first} ${p.last}`] = entry.person_id
      lines[id].push({
        roster_entry_id: entry.id,
        two_made: p.two,
        two_attempted: p.two + 2,
        free_made: p.free ?? 0,
        free_attempted: p.free ?? 0,
        defensive_rebounds: p.reb ?? 0,
        assists: p.ast ?? 0,
      })
    }
    await send(
      `${g}/lineups/${id}`,
      {
        players: entries.map((e) => ({ roster_entry_id: e.id, starter: true })),
      },
      "put",
    )
  }
  await send(`${g}/status`, { status: "live" })
  const home = game.home.registration_id === reg("MKT") ? "MKT" : "TyG"
  const away = home === "MKT" ? "TyG" : "MKT"
  await send(
    `${g}/result`,
    {
      home_score: points(ROSTERS[home]),
      away_score: points(ROSTERS[away]),
    },
    "put",
  )
  await send(`${g}/status`, { status: "final" })
  for (const short of detailed ? ["MKT", "TyG"] : [])
    await send(
      `${g}/box-score/${reg(short)}`,
      { lines: lines[reg(short)] },
      "put",
    )

  const pollUrl = `${apiUrl}/public/orgs/${slug}/tournaments/${tournament.id}/games/${game.id}/public-mvp`
  return {
    slug,
    tournamentId: tournament.id as string,
    gameId: game.id,
    path: `/${slug}/torneos/${tournament.id}/partidos/${game.id}`,
    people,
    /** Un voto desde otro celular (un identificador nuevo). */
    vote: async (name: string) => {
      const r = await request.post(`${pollUrl}/votes`, {
        data: { person_id: people[name], device_id: crypto.randomUUID() },
      })
      expect(r.ok(), await r.text()).toBeTruthy()
    },
    /** Simula que ya pasó el mediodía siguiente: la ruta de desarrollo mueve el cierre. */
    close: () => send(`/private/games/${game.id}/public-mvp/close`, {}),
  }
}
