import FixtureEmpty from "./FixtureEmpty"
import type { FixtureViewProps } from "./types"

/**
 * El fixture de un cuadro de eliminación: la llave con sus rondas, cruces y partidos.
 *
 * TODO(E3.8): el botón "Generar llave" en el estado vacío (y "Borrar fixture" cuando
 * hay), y la llave con sus cruces ("1° de Fase regular", "Ganador del cruce 1"). Este
 * archivo es solo de E3.8.
 */
const KnockoutFixture = ({ fixture }: FixtureViewProps) => {
  if (fixture.rounds.length === 0) {
    return (
      <FixtureEmpty description="Cuando se genere, vas a ver acá la llave con sus cruces." />
    )
  }
  return (
    <ol className="flex flex-col gap-2">
      {fixture.rounds.map((round) => (
        <li key={round.id} className="rounded-lg border bg-card px-4 py-3">
          <span className="font-semibold">{round.name}</span>{" "}
          <span className="text-sm text-muted-foreground tabular">
            {round.matchups.length === 1
              ? "1 cruce"
              : `${round.matchups.length} cruces`}
          </span>
        </li>
      ))}
    </ol>
  )
}

export default KnockoutFixture
