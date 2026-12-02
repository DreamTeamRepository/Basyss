import { useMutation, useQueryClient } from "@tanstack/react-query"
import {
  CalendarClock,
  CalendarPlus,
  RefreshCw,
  Shuffle,
  Trash2,
} from "lucide-react"
import { useState } from "react"

import {
  FixturesService,
  type GamePublic,
  type MatchupSidePublic,
  type RoundPublic,
} from "@/client"
import ConfirmDialog from "@/components/Formats/ConfirmDialog"
import { stagesKey } from "@/components/Formats/queries"
import GameSchedule from "@/components/Games/GameSchedule"
import useScheduleDialogs from "@/components/Games/useScheduleDialogs"
import StandingsTable from "@/components/Standings/StandingsTable"
import { Button } from "@/components/ui/button"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { cn } from "@/lib/utils"
import { handleError } from "@/utils"
import FixtureEmpty from "./FixtureEmpty"
import { gameShortLabel, type SlotsById } from "./labels"
import {
  assignedGames,
  fixtureSummary,
  gamesLabel,
  roundRobinPreview,
  roundRobinSize,
  roundsLabel,
} from "./roundRobin"
import type { FixtureViewProps } from "./types"

interface SideProps {
  side: MatchupSidePublic
  slots: SlotsById
  /** Del lado del local, la sigla queda pegada al "vs." (a la derecha). */
  align?: "start" | "end"
}

/**
 * Un lado de un partido: nombre y sigla del equipo (en el celular, solo la sigla), o la
 * etiqueta del cupo si todavía no tiene equipo ("5° de Fase regular").
 */
const Side = ({ side, slots, align = "start" }: SideProps) => {
  const team = side.slot_id ? slots.get(side.slot_id)?.team : undefined
  if (!team) {
    return (
      <span
        className={cn(
          "min-w-0 break-words text-muted-foreground",
          align === "end" && "text-right",
        )}
      >
        {side.label}
      </span>
    )
  }
  const name = (
    <span className="sr-only md:not-sr-only md:truncate md:font-medium">
      {team.name}
    </span>
  )
  // Si la sigla es el nombre (RN19), en la compu no se repite.
  const same = team.short_name === team.name
  const short = (
    <span
      aria-hidden
      className={cn(
        "shrink-0 font-semibold tabular md:text-xs md:text-muted-foreground",
        same && "md:hidden",
      )}
    >
      {team.short_name}
    </span>
  )
  return (
    <span
      title={team.name}
      className={cn(
        "flex min-w-0 items-center gap-2",
        align === "end" && "justify-end",
      )}
    >
      {align === "end" ? (
        <>
          {name}
          {short}
        </>
      ) : (
        <>
          {short}
          {name}
        </>
      )}
    </span>
  )
}

interface Scheduling {
  /** Solo el administrador programa. */
  onEditGame?: (game: GamePublic, round: RoundPublic) => void
  onScheduleRound?: (round: RoundPublic) => void
}

const GameRow = ({
  game,
  round,
  slots,
  onEditGame,
}: {
  game: GamePublic
  round: RoundPublic
  slots: SlotsById
} & Pick<Scheduling, "onEditGame">) => (
  <li
    aria-label={gameShortLabel(game, slots)}
    className="flex flex-col gap-1.5 px-4 py-2.5"
  >
    <div className="grid min-h-6 grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] items-center gap-3 text-sm">
      <Side side={game.home} slots={slots} align="end" />
      <span className="text-xs text-muted-foreground">vs.</span>
      <Side side={game.away} slots={slots} />
    </div>
    <GameSchedule
      game={game}
      label={gameShortLabel(game, slots)}
      onEdit={onEditGame ? () => onEditGame(game, round) : undefined}
    />
  </li>
)

interface RoundCardProps extends Scheduling {
  round: RoundPublic
  slots: SlotsById
  heading: "h4" | "h5"
}

/** Una fecha: sus partidos (local vs. visitante), con su programación, y el cupo con
 * fecha libre. */
const RoundCard = ({
  round,
  slots,
  heading: Heading,
  onEditGame,
  onScheduleRound,
}: RoundCardProps) => (
  <li>
    <article
      aria-labelledby={`round-${round.id}`}
      className="flex h-full flex-col rounded-lg border bg-card"
    >
      <header className="flex min-h-11 items-center justify-between gap-2 border-b px-4 py-1.5">
        <div className="flex items-baseline gap-2">
          <Heading id={`round-${round.id}`} className="font-semibold">
            {round.name}
          </Heading>
          <span className="text-xs text-muted-foreground tabular">
            {gamesLabel(round.games.length)}
          </span>
        </div>
        {onScheduleRound && (
          <Button
            variant="ghost"
            size="sm"
            className="-mr-2 text-xs"
            onClick={() => onScheduleRound(round)}
          >
            <CalendarClock aria-hidden />
            Programar fecha
          </Button>
        )}
      </header>
      <ol aria-label={`Partidos de la ${round.name}`} className="divide-y">
        {round.games.map((game) => (
          <GameRow
            key={game.id}
            game={game}
            round={round}
            slots={slots}
            onEditGame={onEditGame}
          />
        ))}
      </ol>
      {round.byes.map((bye) => (
        <p
          key={bye.slot_id ?? bye.label}
          className="mt-auto flex min-h-11 items-center gap-2 border-t bg-muted/50 px-4 py-2 text-sm"
        >
          <span className="shrink-0 text-muted-foreground">Libre:</span>
          <Side side={bye} slots={slots} />
        </p>
      ))}
    </article>
  </li>
)

interface RoundListProps extends Scheduling {
  rounds: RoundPublic[]
  slots: SlotsById
  heading: "h4" | "h5"
  label: string
}

const RoundList = ({ rounds, label, ...props }: RoundListProps) => (
  <ol aria-label={label} className="grid gap-3 lg:grid-cols-2">
    {rounds.map((round) => (
      <RoundCard key={round.id} round={round} {...props} />
    ))}
  </ol>
)

/** "3 partidos ya tienen fecha, sede, árbitros o planillero asignados: se pierden." */
const AssignedWarning = ({ count }: { count: number }) =>
  count > 0 ? (
    <span className="mt-3 block font-medium text-foreground">
      {count === 1 ? "1 partido ya tiene" : `${count} partidos ya tienen`}{" "}
      fecha, sede, árbitros o planillero asignados: se pierden.
    </span>
  ) : null

/** El fixture de un cuadro todos contra todos: sus fechas, partidos y fechas libres. */
const RoundRobinFixture = ({
  orgSlug,
  tournamentId,
  group,
  fixture,
  canManage,
}: FixtureViewProps) => {
  const [regenerating, setRegenerating] = useState(false)
  const [drawing, setDrawing] = useState(false)
  const [deleting, setDeleting] = useState(false)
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
  const scheduling: Scheduling = canManage
    ? {
        onEditGame: (game, round) => editGame(game, round.name),
        onScheduleRound: scheduleRound,
      }
    : {}

  const assigned = assignedGames(fixture)
  const games = fixture.rounds.reduce((sum, r) => sum + r.games.length, 0)

  const generate = useMutation({
    mutationFn: ({
      regenerate,
      draw,
    }: {
      regenerate: boolean
      draw: boolean
    }) =>
      FixturesService.generateRoundRobinFixture({
        path,
        // Con partidos asignados, el diálogo ya avisó que se pierden.
        query: {
          ...(regenerate && {
            regenerate: true,
            discard_assignments: assigned > 0,
          }),
          ...(draw && { draw: true }),
        },
      }),
    onSuccess: ({ data }, { regenerate, draw }) => {
      const total = data.rounds.reduce((sum, r) => sum + r.games.length, 0)
      showSuccessToast(
        draw
          ? `Sorteaste el orden de ${group.name} y armaste su fixture`
          : regenerate
            ? `Regeneraste el fixture de ${group.name}`
            : `Generaste el fixture de ${group.name}: ${roundsLabel(data.rounds.length)} y ${gamesLabel(total)}`,
      )
      setRegenerating(false)
      setDrawing(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  const remove = useMutation({
    mutationFn: () => FixturesService.deleteFixture({ path }),
    onSuccess: ({ data }) => {
      showSuccessToast(data.message)
      setDeleting(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: invalidate,
  })

  if (fixture.rounds.length === 0) {
    const slotCount = group.slots.length
    if (slotCount < 2) {
      return (
        <FixtureEmpty description="Necesita al menos 2 cupos para armar el fixture. Sumalos en Formato." />
      )
    }
    const pending = group.slots.some((slot) => !slot.team)
    return (
      <FixtureEmpty
        description={`${roundRobinPreview(slotCount, group.legs)}.${
          pending
            ? " Los cupos que salen de otro cuadro se cruzan igual y se completan cuando ese cuadro termine."
            : ""
        }${canManage ? " Sale del orden de los cupos en Formato, o de uno sorteado al azar." : ""}`}
      >
        {canManage && (
          <div className="flex flex-wrap justify-center gap-2">
            <LoadingButton
              loading={generate.isPending && !generate.variables?.draw}
              disabled={generate.isPending}
              onClick={() =>
                generate.mutate({ regenerate: false, draw: false })
              }
            >
              <CalendarPlus aria-hidden />
              Generar fixture
            </LoadingButton>
            <LoadingButton
              variant="outline"
              loading={generate.isPending && generate.variables?.draw}
              disabled={generate.isPending}
              onClick={() => generate.mutate({ regenerate: false, draw: true })}
            >
              <Shuffle aria-hidden />
              Sortear el orden
            </LoadingButton>
          </div>
        )}
      </FixtureEmpty>
    )
  }

  const perLeg = roundRobinSize(group.slots.length, 1).rounds
  const legs =
    group.legs === 2 && fixture.rounds.length === perLeg * 2
      ? [
          { label: "Primera rueda", rounds: fixture.rounds.slice(0, perLeg) },
          { label: "Segunda rueda", rounds: fixture.rounds.slice(perLeg) },
        ]
      : null
  const what = (
    <>
      el fixture de <strong>{group.name}</strong> (
      {roundsLabel(fixture.rounds.length)} y {gamesLabel(games)})
    </>
  )

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <p className="text-sm text-muted-foreground tabular">
          {fixtureSummary(fixture, group.legs)}
        </p>
        {canManage && (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => setRegenerating(true)}>
              <RefreshCw aria-hidden />
              Regenerar
            </Button>
            <Button variant="outline" onClick={() => setDrawing(true)}>
              <Shuffle aria-hidden />
              Sortear el orden
            </Button>
            <Button variant="outline" onClick={() => setDeleting(true)}>
              <Trash2 aria-hidden />
              Borrar fixture
            </Button>
          </div>
        )}
      </div>

      <StandingsTable
        orgSlug={orgSlug}
        tournamentId={tournamentId}
        groupId={group.id}
        groupName={group.name}
      />

      {legs ? (
        legs.map((leg) => (
          <section
            key={leg.label}
            aria-label={leg.label}
            className="flex flex-col gap-3"
          >
            <h4 className="type-label text-muted-foreground">{leg.label}</h4>
            <RoundList
              rounds={leg.rounds}
              slots={slots}
              heading="h5"
              label={`Fechas de la ${leg.label.toLowerCase()}`}
              {...scheduling}
            />
          </section>
        ))
      ) : (
        <RoundList
          rounds={fixture.rounds}
          slots={slots}
          heading="h4"
          label={`Fechas de ${group.name}`}
          {...scheduling}
        />
      )}

      {canManage && (
        <>
          {dialogs}
          <ConfirmDialog
            open={regenerating}
            onOpenChange={setRegenerating}
            title="Regenerar fixture"
            description={
              <>
                Se borra {what} y se vuelve a armar con los mismos cupos, en el
                mismo orden. Para cambiar los cruces, sorteá el orden, o borrá
                el fixture y reordená los cupos en Formato.
                <AssignedWarning count={assigned} />
              </>
            }
            confirmLabel="Regenerar"
            loading={generate.isPending}
            onConfirm={() => generate.mutate({ regenerate: true, draw: false })}
          />
          <ConfirmDialog
            open={drawing}
            onOpenChange={setDrawing}
            title="Sortear el orden"
            description={
              <>
                Se sortea al azar el orden de los cupos de{" "}
                <strong>{group.name}</strong>, sin tener en cuenta el actual, y
                se reemplaza {what} por uno nuevo con ese orden.
                <AssignedWarning count={assigned} />
              </>
            }
            confirmLabel="Sortear"
            loading={generate.isPending}
            onConfirm={() => generate.mutate({ regenerate: true, draw: true })}
          />
          <ConfirmDialog
            open={deleting}
            onOpenChange={setDeleting}
            title="Borrar fixture"
            description={
              <>
                ¿Borrar {what}? Después podés cambiar sus cupos y volver a
                generarlo.
                <AssignedWarning count={assigned} />
              </>
            }
            confirmLabel="Borrar"
            loading={remove.isPending}
            onConfirm={() => remove.mutate()}
          />
        </>
      )}
    </div>
  )
}

export default RoundRobinFixture
