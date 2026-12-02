import type { FixturePublic, GamePublic } from "@/client"

const plural = (count: number, one: string, many: string) =>
  `${count} ${count === 1 ? one : many}`

export const roundsLabel = (count: number) => plural(count, "fecha", "fechas")
export const gamesLabel = (count: number) =>
  plural(count, "partido", "partidos")

/** Las fechas y los partidos de un todos contra todos de `slots` cupos a `legs` ruedas. */
export const roundRobinSize = (slots: number, legs: number) => ({
  rounds: (slots % 2 === 0 ? slots - 1 : slots) * legs,
  games: ((slots * (slots - 1)) / 2) * legs,
  byes: slots % 2 === 1,
})

const byesLabel = (legs: number) =>
  legs === 2
    ? "una fecha libre por equipo en cada rueda"
    : "una fecha libre por equipo"

/**
 * Lo que va a generar el botón: "Todos contra todos a una rueda: 7 fechas, 21 partidos,
 * una fecha libre por equipo".
 */
export const roundRobinPreview = (slots: number, legs: number) => {
  const { rounds, games, byes } = roundRobinSize(slots, legs)
  const parts = [roundsLabel(rounds), gamesLabel(games)]
  if (byes) parts.push(byesLabel(legs))
  const format =
    legs === 2
      ? "Todos contra todos a dos ruedas, con la localía invertida en la segunda"
      : "Todos contra todos a una rueda"
  return `${format}: ${parts.join(", ")}`
}

/** Lo generado: "7 fechas · 21 partidos · una fecha libre por equipo". */
export const fixtureSummary = (fixture: FixturePublic, legs: number) => {
  const games = fixture.rounds.reduce((sum, r) => sum + r.games.length, 0)
  const parts = [roundsLabel(fixture.rounds.length), gamesLabel(games)]
  if (fixture.rounds.some((r) => r.byes.length > 0)) parts.push(byesLabel(legs))
  return parts.join(" · ")
}

/** Un partido con algo asignado que se pierde al regenerar o borrar el fixture. */
const isAssigned = (game: GamePublic) =>
  game.scheduled_at != null ||
  game.venue_id != null ||
  game.scorekeeper_user_id != null ||
  game.referee_ids.length > 0

export const assignedGames = (fixture: FixturePublic) =>
  fixture.rounds.reduce((sum, r) => sum + r.games.filter(isAssigned).length, 0)
