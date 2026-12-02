import type { GamePublic, GroupSlotPublic, MatchupSidePublic } from "@/client"

export type SlotsById = Map<string, GroupSlotPublic>

/** Cómo se nombra un lado en poco lugar: la sigla del equipo o la etiqueta del cupo. */
export const shortLabel = (side: MatchupSidePublic, slots: SlotsById) => {
  const team = side.slot_id ? slots.get(side.slot_id)?.team : undefined
  return team?.short_name ?? side.label
}

/** "MKT vs. TyG". */
export const gameShortLabel = (game: GamePublic, slots: SlotsById) =>
  `${shortLabel(game.home, slots)} vs. ${shortLabel(game.away, slots)}`
