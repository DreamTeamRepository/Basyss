import type { PlayPublic } from "@/client"

export type Side = "home" | "away"

export const other = (side: Side): Side => (side === "home" ? "away" : "home")

/** Lo que la mesa necesita saber del partido, sacado de las jugadas que cuentan (en
 * orden de juego). El servidor es la fuente de verdad: esto solo ordena la pantalla. */
export interface MesaState {
  period: number
  started: boolean
  onCourt: Record<Side, string[]>
  fouls: Record<string, number>
  teamFouls: Record<Side, number>
  timeouts: Record<Side, number>
  lastRivalFoul: Record<Side, PlayPublic | undefined>
  lastMissedShot: Record<Side, PlayPublic | undefined>
  freeThrowsOf: Record<string, number>
}

export function mesaState(plays: PlayPublic[]): MesaState {
  const state: MesaState = {
    period: 1,
    started: false,
    onCourt: { home: [], away: [] },
    fouls: {},
    teamFouls: { home: 0, away: 0 },
    timeouts: { home: 0, away: 0 },
    lastRivalFoul: { home: undefined, away: undefined },
    lastMissedShot: { home: undefined, away: undefined },
    freeThrowsOf: {},
  }
  for (const play of plays) {
    if (!play.effective) continue
    const side = play.side as Side | null
    if (play.period !== state.period) {
      state.period = play.period
      state.teamFouls = { home: 0, away: 0 }
      state.started = false
    }
    switch (play.kind) {
      case "period_start":
        state.started = true
        break
      case "period_end":
        state.started = false
        break
      case "starters":
        if (side) state.onCourt[side] = [...(play.starters ?? [])]
        break
      case "substitution":
        if (side && play.roster_entry_id && play.player_in_id) {
          state.onCourt[side] = state.onCourt[side].map((id) =>
            id === play.roster_entry_id ? (play.player_in_id as string) : id,
          )
        }
        break
      case "foul":
        if (side) {
          state.teamFouls[side] += 1
          // La falta de un equipo da libres al otro.
          state.lastRivalFoul[other(side)] = play
          if (play.roster_entry_id)
            state.fouls[play.roster_entry_id] =
              (state.fouls[play.roster_entry_id] ?? 0) + 1
        }
        break
      case "free_throw":
        if (play.linked_play_id)
          state.freeThrowsOf[play.linked_play_id] =
            (state.freeThrowsOf[play.linked_play_id] ?? 0) + 1
        if (side && play.made === false) state.lastMissedShot[side] = play
        break
      case "shot":
        if (side && play.made === false) state.lastMissedShot[side] = play
        break
      case "timeout":
        if (side) state.timeouts[side] += 1
        break
    }
  }
  return state
}

export const formatClock = (ms: number) => {
  const total = Math.ceil(ms / 1000)
  const minutes = Math.floor(total / 60)
  const seconds = total % 60
  return `${minutes}:${seconds.toString().padStart(2, "0")}`
}
