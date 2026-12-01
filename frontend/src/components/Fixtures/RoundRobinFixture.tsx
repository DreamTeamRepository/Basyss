import FixtureEmpty from "./FixtureEmpty"
import type { FixtureViewProps } from "./types"

/**
 * El fixture de un cuadro todos contra todos: sus fechas y partidos.
 *
 * TODO(E3.7): el botón "Generar fixture" en el estado vacío (y "Borrar fixture" cuando
 * hay), y las fechas con sus partidos y la fecha libre. Este archivo es solo de E3.7.
 */
const RoundRobinFixture = ({ fixture }: FixtureViewProps) => {
  if (fixture.rounds.length === 0) {
    return (
      <FixtureEmpty description="Cuando se genere, vas a ver acá las fechas con sus partidos." />
    )
  }
  return (
    <ol className="flex flex-col gap-2">
      {fixture.rounds.map((round) => (
        <li key={round.id} className="rounded-lg border bg-card px-4 py-3">
          <span className="font-semibold">{round.name}</span>{" "}
          <span className="text-sm text-muted-foreground tabular">
            {round.games.length === 1
              ? "1 partido"
              : `${round.games.length} partidos`}
          </span>
        </li>
      ))}
    </ol>
  )
}

export default RoundRobinFixture
