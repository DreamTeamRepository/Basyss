import type { PublicAchievement } from "@/client"

/** Los tipos de logro, del más importante al menos (#263): el orden de la placa "Tus
 * logros del torneo" y de "Logros del partido". Los récords personales van al final
 * porque son los más comunes (un jugador con pocos partidos los suma seguido). */
export const ACHIEVEMENT_PRIORITY: PublicAchievement["kind"][] = [
  "first_triple_double",
  "points_milestone",
  "round_mvp",
  "first_double_double",
  "game_mvp",
  "scoring_streak",
  "round_ideal_team",
  "public_mvp",
  "personal_record",
]

/** El lugar del tipo en `ACHIEVEMENT_PRIORITY` (uno nuevo que no esté, al final). */
export const achievementRank = (kind: PublicAchievement["kind"]) => {
  const index = ACHIEVEMENT_PRIORITY.indexOf(kind)
  return index === -1 ? ACHIEVEMENT_PRIORITY.length : index
}

/** Ordena por importancia; los del mismo tipo quedan en el orden en que venían (el
 * `sort` de JavaScript es estable). */
export const byImportance = <T extends { kind: PublicAchievement["kind"] }>(
  items: T[],
) =>
  [...items].sort((a, b) => achievementRank(a.kind) - achievementRank(b.kind))
