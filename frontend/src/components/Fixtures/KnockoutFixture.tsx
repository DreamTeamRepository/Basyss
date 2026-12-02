import { useMutation, useQueryClient } from "@tanstack/react-query"
import { CalendarClock, RefreshCw, Shuffle, Trash2 } from "lucide-react"
import { type ReactElement, useState } from "react"

import {
  FixturesService,
  type GamePublic,
  type MatchupPublic,
  type MatchupSidePublic,
  type RoundPublic,
} from "@/client"
import ConfirmDialog from "@/components/Formats/ConfirmDialog"
import { stagesKey } from "@/components/Formats/queries"
import GameSchedule from "@/components/Games/GameSchedule"
import useScheduleDialogs from "@/components/Games/useScheduleDialogs"
import { Button } from "@/components/ui/button"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"
import FixtureEmpty from "./FixtureEmpty"
import { bracketPreview, firstRoundSlots } from "./knockout"
import { gameShortLabel, type SlotsById, shortLabel } from "./labels"
import type { FixtureViewProps } from "./types"

const THIRD_PLACE = "Tercer puesto"

const plural = (count: number, one: string, many: string) =>
  `${count} ${count === 1 ? one : many}`

/** Un lado de un cruce: el cupo con su número de siembra, o de dónde sale. */
const SideRow = ({
  side,
  slots,
}: {
  side: MatchupSidePublic
  slots: SlotsById
}) => {
  const slot = side.slot_id ? slots.get(side.slot_id) : undefined
  return (
    <li className="flex h-9 min-w-0 items-center gap-2 px-3 text-sm">
      <span
        aria-hidden={!slot}
        title={slot ? `Cupo ${slot.seed}` : undefined}
        className={cn(
          "flex size-5 shrink-0 items-center justify-center rounded-sm text-[11px] font-semibold tabular",
          slot ? "bg-muted text-muted-foreground" : "invisible",
        )}
      >
        {slot?.seed}
      </span>
      <span
        className={cn(
          "min-w-0 flex-1 truncate",
          slot?.team ? "font-medium" : "text-muted-foreground",
        )}
        title={side.label}
      >
        {side.label}
      </span>
    </li>
  )
}

/** "El 3 se juega solo si hace falta." o "El 4 y el 5 se juegan solo si hacen falta." */
const ifNeededNote = (games: GamePublic[]) => {
  const numbers = games
    .filter((game) => game.if_needed)
    .map((game) => `el ${game.game_number}`)
  if (numbers.length === 0) return ""
  const list =
    numbers.length === 1
      ? numbers[0]
      : `${numbers.slice(0, -1).join(", ")} y ${numbers[numbers.length - 1]}`
  const verb =
    numbers.length === 1
      ? "se juega solo si hace falta"
      : "se juegan solo si hacen falta"
  return `${list.charAt(0).toUpperCase()}${list.slice(1)} ${verb}.`
}

/** Programar un partido (solo el administrador). */
type EditGame = ((game: GamePublic) => void) | undefined

/**
 * Un cruce: sus dos lados y la programación de su partido o, si es una serie, sus
 * partidos con la localía y la programación de cada uno.
 */
const MatchupCard = ({
  matchup,
  games,
  slots,
  onEditGame,
}: {
  matchup: MatchupPublic
  games: GamePublic[]
  slots: SlotsById
  onEditGame: EditGame
}) => (
  <article
    aria-label={`Cruce ${matchup.number}`}
    className="w-full min-w-0 rounded-lg border bg-card"
  >
    <header className="flex items-center justify-between gap-2 border-b px-3 py-1.5">
      <span className="type-label text-muted-foreground">
        Cruce {matchup.number}
      </span>
      {matchup.best_of > 1 && (
        <span className="text-xs text-muted-foreground">
          Al mejor de {matchup.best_of}
        </span>
      )}
    </header>
    <ul className="divide-y">
      <SideRow side={matchup.home} slots={slots} />
      <SideRow side={matchup.away} slots={slots} />
    </ul>
    {matchup.best_of === 1 && games[0] && (
      <GameSchedule
        game={games[0]}
        label={gameShortLabel(games[0], slots)}
        onEdit={onEditGame}
        className="border-t px-3 py-2"
      />
    )}
    {matchup.best_of > 1 && games.length > 0 && (
      <div className="flex flex-col gap-1.5 border-t bg-muted/40 px-3 py-2 text-xs">
        <ol
          aria-label={`Partidos del cruce ${matchup.number}`}
          className="flex flex-col divide-y"
        >
          {games.map((game) => (
            <li key={game.id} className="flex flex-col gap-1 py-1">
              <span
                className={cn(
                  "flex min-w-0 items-center gap-2",
                  game.if_needed && "text-muted-foreground",
                )}
              >
                <span className="w-16 shrink-0 text-muted-foreground tabular">
                  Partido {game.game_number}
                  {game.if_needed && (
                    <span className="sr-only"> (si hace falta)</span>
                  )}
                </span>
                <span
                  className="min-w-0 flex-1 truncate"
                  title={game.home.label}
                >
                  <span className="text-muted-foreground">Local </span>
                  {shortLabel(game.home, slots)}
                </span>
              </span>
              <GameSchedule
                game={game}
                label={`${gameShortLabel(game, slots)}, partido ${game.game_number}`}
                onEdit={onEditGame}
              />
            </li>
          ))}
        </ol>
        {ifNeededNote(games) && (
          <p aria-hidden className="text-muted-foreground">
            {ifNeededNote(games)}
          </p>
        )}
      </div>
    )}
  </article>
)

/** Un cupo que pasa la primera ronda sin jugar. */
const ByeCard = ({
  side,
  seed,
}: {
  side?: MatchupSidePublic
  seed: number
}) => (
  <article
    aria-label={`Pasa directo: ${side?.label ?? `cupo ${seed}`}`}
    className="w-full min-w-0 rounded-lg border border-dashed"
  >
    <header className="border-b border-dashed px-3 py-1.5">
      <span className="type-label text-muted-foreground">Pasa directo</span>
    </header>
    <ul>
      <li className="flex h-9 min-w-0 items-center gap-2 px-3 text-sm">
        <span className="flex size-5 shrink-0 items-center justify-center rounded-sm bg-muted text-[11px] font-semibold text-muted-foreground tabular">
          {seed}
        </span>
        <span className="min-w-0 flex-1 truncate font-medium">
          {side?.label}
        </span>
      </li>
      <li className="flex h-9 items-center px-3 text-xs text-muted-foreground">
        Sin rival en esta ronda
      </li>
    </ul>
  </article>
)

const gamesOf = (round: RoundPublic, matchup: MatchupPublic) =>
  round.games.filter((game) => game.matchup_id === matchup.id)

/**
 * El encabezado de una ronda, con el atajo para programarla entera. Es solo un ícono con
 * contorno, para que no se confunda con el "Programar" de cada cruce y no parta el título
 * en la columna angosta.
 */
const RoundHeading = ({
  round,
  onScheduleRound,
}: {
  round: RoundPublic
  onScheduleRound?: (round: RoundPublic) => void
}) => (
  <div className="flex min-h-8 items-center justify-between gap-2">
    <h4 className="text-sm font-semibold">
      {round.name}{" "}
      <span className="font-normal text-muted-foreground tabular">
        · {plural(round.matchups.length, "cruce", "cruces")}
      </span>
    </h4>
    {onScheduleRound && (
      <Button
        variant="outline"
        size="icon"
        className="size-8 shrink-0"
        aria-label={`Programar ${round.name} entera`}
        title="Programar la ronda entera"
        onClick={() => onScheduleRound(round)}
      >
        <CalendarClock aria-hidden />
      </Button>
    )}
  </div>
)

/**
 * Una ronda de la llave. En el escritorio es una columna y cada cruce ocupa la misma
 * altura, así queda a la par de los dos cruces de los que sale; en el celular, las rondas
 * van una debajo de la otra.
 */
const RoundColumn = ({
  round,
  slots,
  slotCount,
  first,
  onEditGame,
  onScheduleRound,
}: {
  round: RoundPublic
  slots: SlotsById
  slotCount: number
  first: boolean
  onEditGame?: (game: GamePublic, round: RoundPublic) => void
  onScheduleRound?: (round: RoundPublic) => void
}) => {
  const card = (matchup: MatchupPublic) => (
    <MatchupCard
      key={matchup.id}
      matchup={matchup}
      games={gamesOf(round, matchup)}
      slots={slots}
      onEditGame={onEditGame ? (game) => onEditGame(game, round) : undefined}
    />
  )
  let items: ReactElement[] = round.matchups.map(card)
  const byes = round.byes ?? []
  if (first && byes.length > 0) {
    // Con cupos que pasan directo, los lugares siguen el orden de la llave.
    const bySeed = new Map(
      byes.flatMap((bye) => {
        const seed = bye.slot_id ? slots.get(bye.slot_id)?.seed : undefined
        return seed ? [[seed, bye] as const] : []
      }),
    )
    const matchups = [...round.matchups]
    items = firstRoundSlots(slotCount).flatMap((place) => {
      if (place.kind === "bye") {
        return [
          <ByeCard
            key={`bye-${place.seed}`}
            seed={place.seed}
            side={bySeed.get(place.seed)}
          />,
        ]
      }
      const matchup = matchups.shift()
      return matchup ? [card(matchup)] : []
    })
  }

  return (
    <li
      aria-label={round.name}
      className="flex min-w-0 flex-col gap-3 md:w-64 md:shrink-0"
    >
      <RoundHeading round={round} onScheduleRound={onScheduleRound} />
      <ul className="flex flex-1 flex-col gap-3">
        {items.map((item) => (
          <li key={item.key} className="flex md:flex-1 md:items-center">
            {item}
          </li>
        ))}
      </ul>
    </li>
  )
}

/**
 * El fixture de un cuadro de eliminación: la llave con sus rondas, cruces y partidos.
 * Sin fixture, el administrador la arma; con fixture, la regenera o la borra.
 */
const KnockoutFixture = ({
  orgSlug,
  tournamentId,
  group,
  fixture,
  canManage,
}: FixtureViewProps) => {
  const [confirm, setConfirm] = useState<
    "regenerate" | "draw" | "delete" | null
  >(null)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const path = {
    org_slug: orgSlug,
    tournament_id: tournamentId,
    group_id: group.id,
  }
  const invalidate = () =>
    queryClient.invalidateQueries({
      queryKey: stagesKey(orgSlug, tournamentId),
    })

  const slots: SlotsById = new Map(group.slots.map((slot) => [slot.id, slot]))
  const { editGame, scheduleRound, dialogs } = useScheduleDialogs({
    orgSlug,
    tournamentId,
    groupId: group.id,
    gameLabel: (game) => gameShortLabel(game, slots),
  })
  const onEditGame = canManage
    ? (game: GamePublic, round: RoundPublic) =>
        editGame(
          game,
          round.games.filter((g) => g.matchup_id === game.matchup_id).length > 1
            ? `${round.name} · Partido ${game.game_number}`
            : round.name,
        )
    : undefined
  const onScheduleRound = canManage ? scheduleRound : undefined

  const games = fixture.rounds.flatMap((round) => round.games)
  const hasAssignments = games.some(
    (game) =>
      game.scheduled_at ||
      game.venue_id ||
      game.scorekeeper_user_id ||
      game.referee_ids.length > 0,
  )

  const build = useMutation({
    mutationFn: ({
      regenerate,
      draw,
    }: {
      regenerate: boolean
      draw: boolean
    }) =>
      FixturesService.generateKnockoutFixture({
        path,
        query: {
          regenerate,
          discard_assignments: regenerate && hasAssignments,
          ...(draw && { draw: true }),
        },
      }),
    onSuccess: (_, { regenerate, draw }) => {
      showSuccessToast(
        draw
          ? `Sorteaste los cruces de ${group.name} y armaste la llave`
          : regenerate
            ? `Regeneraste la llave de ${group.name}`
            : `Armaste la llave de ${group.name}`,
      )
      setConfirm(null)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  const remove = useMutation({
    mutationFn: () => FixturesService.deleteFixture({ path }),
    onSuccess: () => {
      showSuccessToast(`Borraste el fixture de ${group.name}`)
      setConfirm(null)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  const slotCount = group.slots.length
  // Se sortea solo con cupos de equipos: las posiciones de otro cuadro las define la tabla.
  const canDraw = canManage && group.slots.every((slot) => slot.registration_id)

  if (fixture.rounds.length === 0) {
    if (slotCount < 2) {
      return (
        <FixtureEmpty description="Para armar la llave, el cuadro necesita al menos 2 cupos. Sumáselos en Formato." />
      )
    }
    return (
      <FixtureEmpty
        description={`${bracketPreview(group, slotCount)} Los números son los cupos, en el orden de Formato${canDraw ? " o en uno sorteado al azar" : ""}.`}
      >
        {canManage && (
          <div className="flex flex-wrap justify-center gap-2">
            <LoadingButton
              loading={build.isPending && !build.variables?.draw}
              disabled={build.isPending}
              onClick={() => build.mutate({ regenerate: false, draw: false })}
            >
              Armar llave
            </LoadingButton>
            {canDraw && (
              <LoadingButton
                variant="outline"
                loading={build.isPending && build.variables?.draw}
                disabled={build.isPending}
                onClick={() => build.mutate({ regenerate: false, draw: true })}
              >
                <Shuffle aria-hidden />
                Sortear los cruces
              </LoadingButton>
            )}
          </div>
        )}
      </FixtureEmpty>
    )
  }

  const bracketRounds = fixture.rounds.filter(
    (round) => round.name !== THIRD_PLACE,
  )
  const third = fixture.rounds.find((round) => round.name === THIRD_PLACE)
  const matchupCount = fixture.rounds.reduce(
    (total, round) => total + round.matchups.length,
    0,
  )
  const ifNeeded = games.filter((game) => game.if_needed).length
  const toBeDefined = fixture.rounds.some((round) =>
    round.matchups.some(
      (matchup) =>
        !matchup.home.slot_id &&
        !matchup.home.from_matchup_id &&
        !matchup.away.slot_id &&
        !matchup.away.from_matchup_id,
    ),
  )

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <p className="text-sm text-muted-foreground tabular">
          {plural(matchupCount, "cruce", "cruces")} ·{" "}
          {plural(games.length, "partido", "partidos")}
          {ifNeeded > 0 && ` (${ifNeeded} si hace falta)`}
        </p>
        {canManage && (
          <div className="flex flex-wrap gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setConfirm("regenerate")}
            >
              <RefreshCw aria-hidden />
              Regenerar llave
            </Button>
            {canDraw && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => setConfirm("draw")}
              >
                <Shuffle aria-hidden />
                Sortear los cruces
              </Button>
            )}
            <Button
              variant="outline"
              size="sm"
              onClick={() => setConfirm("delete")}
            >
              <Trash2 aria-hidden />
              Borrar fixture
            </Button>
          </div>
        )}
      </div>

      {toBeDefined && (
        <p className="text-sm text-muted-foreground">
          Los cruces "A definir" se arman cuando termina la ronda anterior: el
          mejor clasificado que sigue en pie contra el peor.
        </p>
      )}

      <div className="min-w-0 md:overflow-x-auto">
        <ol
          aria-label={`Llave de ${group.name}`}
          className="flex flex-col gap-6 md:w-max md:flex-row md:gap-8 md:pb-2"
        >
          {bracketRounds.map((round, index) => (
            <RoundColumn
              key={round.id}
              round={round}
              slots={slots}
              slotCount={slotCount}
              first={index === 0}
              onEditGame={onEditGame}
              onScheduleRound={onScheduleRound}
            />
          ))}
        </ol>
      </div>

      {third && (
        <section
          aria-label={THIRD_PLACE}
          className="flex flex-col gap-3 border-t pt-4 md:w-64"
        >
          <RoundHeading round={third} onScheduleRound={onScheduleRound} />
          {third.matchups.map((matchup) => (
            <MatchupCard
              key={matchup.id}
              matchup={matchup}
              games={gamesOf(third, matchup)}
              slots={slots}
              onEditGame={
                onEditGame ? (game) => onEditGame(game, third) : undefined
              }
            />
          ))}
        </section>
      )}

      {canManage && dialogs}
      <ConfirmDialog
        open={confirm === "regenerate"}
        onOpenChange={(open) => !open && setConfirm(null)}
        title={`¿Regenerar la llave de ${group.name}?`}
        description={
          hasAssignments
            ? "Se vuelven a armar las rondas, los cruces y los partidos. Algunos partidos ya tienen fecha, sede, árbitros o planillero: se pierden esas asignaciones."
            : "Se vuelven a armar las rondas, los cruces y los partidos con los cupos en el orden de Formato."
        }
        confirmLabel="Regenerar"
        loading={build.isPending}
        onConfirm={() => build.mutate({ regenerate: true, draw: false })}
      />
      <ConfirmDialog
        open={confirm === "draw"}
        onOpenChange={(open) => !open && setConfirm(null)}
        title={`¿Sortear los cruces de ${group.name}?`}
        description={
          hasAssignments
            ? "Se sortea al azar el orden de los cupos, sin tener en cuenta el actual, y la llave se arma de nuevo con ese orden. Algunos partidos ya tienen fecha, sede, árbitros o planillero: se pierden esas asignaciones."
            : "Se sortea al azar el orden de los cupos, sin tener en cuenta el actual, y la llave se arma de nuevo con ese orden."
        }
        confirmLabel="Sortear"
        loading={build.isPending}
        onConfirm={() => build.mutate({ regenerate: true, draw: true })}
      />
      <ConfirmDialog
        open={confirm === "delete"}
        onOpenChange={(open) => !open && setConfirm(null)}
        title={`¿Borrar el fixture de ${group.name}?`}
        description="Se borran las rondas, los cruces y los partidos de la llave. Después podés cambiar el formato o los cupos del cuadro y volver a armarla."
        confirmLabel="Borrar fixture"
        loading={remove.isPending}
        onConfirm={() => remove.mutate()}
      />
    </div>
  )
}

export default KnockoutFixture
