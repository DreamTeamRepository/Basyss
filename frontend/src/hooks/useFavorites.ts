import { useCallback, useMemo, useSyncExternalStore } from "react"

/** Los favoritos (E13.5): los equipos y jugadores que alguien sigue, guardados solo en
 * su dispositivo (sin cuenta y sin mandar nada al servidor), por organización. Se
 * sincronizan entre pestañas con el evento `storage` y aguantan datos rotos o un
 * `localStorage` que no se puede usar (modo privado): ahí quedan en memoria mientras
 * dure la pestaña. */

/** Si cambia la forma de lo guardado, se sube la versión y se migra o se descarta. */
export const FAVORITES_KEY = "basyss:favoritos:v1"

/** Un equipo seguido: por su id, el mismo en todos sus torneos (no por la
 * inscripción). El nombre y la última página donde se lo siguió sirven para mostrarlo
 * sin pedir nada y para enlazarlo cuando no tiene partidos. */
export interface FavoriteTeam {
  id: string
  name: string
  tournamentId: string
  registrationId: string
}

/** Un jugador seguido, por su persona. Nunca un menor. */
export interface FavoritePlayer {
  id: string
  name: string
  tournamentId: string
}

export interface OrgFavorites {
  teams: FavoriteTeam[]
  players: FavoritePlayer[]
}

type Store = Record<string, OrgFavorites>

const EMPTY: OrgFavorites = { teams: [], players: [] }
const NO_STORE: Store = {}

const isText = (value: unknown): value is string =>
  typeof value === "string" && value.length > 0

const record = (value: unknown): Record<string, unknown> | null =>
  value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : null

const uniqueBy = <T extends { id: string }>(items: T[]) => {
  const seen = new Set<string>()
  return items.filter((item) => !seen.has(item.id) && seen.add(item.id))
}

const parseTeams = (value: unknown): FavoriteTeam[] =>
  Array.isArray(value)
    ? uniqueBy(
        value.flatMap((raw) => {
          const t = record(raw)
          return t &&
            isText(t.id) &&
            isText(t.name) &&
            isText(t.tournamentId) &&
            isText(t.registrationId)
            ? [
                {
                  id: t.id,
                  name: t.name,
                  tournamentId: t.tournamentId,
                  registrationId: t.registrationId,
                },
              ]
            : []
        }),
      )
    : []

const parsePlayers = (value: unknown): FavoritePlayer[] =>
  Array.isArray(value)
    ? uniqueBy(
        value.flatMap((raw) => {
          const p = record(raw)
          return p && isText(p.id) && isText(p.name) && isText(p.tournamentId)
            ? [{ id: p.id, name: p.name, tournamentId: p.tournamentId }]
            : []
        }),
      )
    : []

/** Lo guardado, sin lo que no tenga la forma esperada: un dato roto no rompe la
 * página, se ignora. */
export const parseFavorites = (raw: string | null): Store => {
  if (!raw) return {}
  let data: unknown
  try {
    data = JSON.parse(raw)
  } catch {
    return {}
  }
  const orgs = record(data)
  if (!orgs) return {}
  const store: Store = {}
  for (const [slug, value] of Object.entries(orgs)) {
    const org = record(value)
    if (!org) continue
    const favorites = {
      teams: parseTeams(org.teams),
      players: parsePlayers(org.players),
    }
    if (favorites.teams.length || favorites.players.length)
      store[slug] = favorites
  }
  return store
}

// Si el navegador no deja usar localStorage, lo seguido vive acá hasta cerrar la
// pestaña.
let memory: string | null = null
let inMemory = false
let cachedRaw: string | null | undefined
let cachedStore: Store = {}
const listeners = new Set<() => void>()

const readRaw = (): string | null => {
  if (inMemory) return memory
  try {
    return window.localStorage.getItem(FAVORITES_KEY)
  } catch {
    inMemory = true
    return memory
  }
}

const getStore = (): Store => {
  const raw = readRaw()
  if (raw !== cachedRaw) {
    cachedRaw = raw
    cachedStore = parseFavorites(raw)
  }
  return cachedStore
}

const writeStore = (store: Store) => {
  const raw = JSON.stringify(store)
  memory = raw
  if (!inMemory) {
    try {
      window.localStorage.setItem(FAVORITES_KEY, raw)
    } catch {
      // Modo privado o sin lugar: desde acá, en memoria.
      inMemory = true
    }
  }
  for (const listener of listeners) listener()
}

const subscribe = (listener: () => void) => {
  listeners.add(listener)
  // Otra pestaña cambió lo seguido (o borró todo el almacenamiento).
  const onStorage = (event: StorageEvent) => {
    if (event.key === FAVORITES_KEY || event.key === null) listener()
  }
  window.addEventListener("storage", onStorage)
  return () => {
    listeners.delete(listener)
    window.removeEventListener("storage", onStorage)
  }
}

const update = (
  orgSlug: string,
  change: (org: OrgFavorites) => OrgFavorites,
) => {
  const store = getStore()
  const next = change(store[orgSlug] ?? EMPTY)
  const { [orgSlug]: _, ...rest } = store
  writeStore(
    next.teams.length || next.players.length
      ? { ...rest, [orgSlug]: next }
      : rest,
  )
}

/** Lo que se sigue en una organización, y cómo seguir o dejar de seguir. */
export function useFavorites(orgSlug: string) {
  const store = useSyncExternalStore(subscribe, getStore, () => NO_STORE)
  const favorites = store[orgSlug] ?? EMPTY

  const toggleTeam = useCallback(
    (team: FavoriteTeam) =>
      update(orgSlug, (org) => ({
        ...org,
        teams: org.teams.some((t) => t.id === team.id)
          ? org.teams.filter((t) => t.id !== team.id)
          : [...org.teams, team],
      })),
    [orgSlug],
  )
  const togglePlayer = useCallback(
    (player: FavoritePlayer) =>
      update(orgSlug, (org) => ({
        ...org,
        players: org.players.some((p) => p.id === player.id)
          ? org.players.filter((p) => p.id !== player.id)
          : [...org.players, player],
      })),
    [orgSlug],
  )

  return useMemo(
    () => ({
      teams: favorites.teams,
      players: favorites.players,
      hasAny: favorites.teams.length > 0 || favorites.players.length > 0,
      followsTeam: (id: string) => favorites.teams.some((t) => t.id === id),
      followsPlayer: (id: string) => favorites.players.some((p) => p.id === id),
      toggleTeam,
      togglePlayer,
    }),
    [favorites, toggleTeam, togglePlayer],
  )
}
