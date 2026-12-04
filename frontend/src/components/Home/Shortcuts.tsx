import { useQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import {
  CalendarClock,
  ClipboardPen,
  type LucideIcon,
  MailPlus,
  UserRoundCog,
} from "lucide-react"
import { type ReactNode, useState } from "react"

import type {
  HomePending,
  HomeRoundToSchedule,
  TournamentGamePublic,
} from "@/client"
import { fixtureQueryOptions } from "@/components/Formats/queries"
import { GameResultButton } from "@/components/Games/GameSchedule"
import GameScheduleDialog from "@/components/Games/GameScheduleDialog"
import RoundScheduleDialog from "@/components/Games/RoundScheduleDialog"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { formatGameDate, gamesCount } from "@/lib/schedule"
import { cn } from "@/lib/utils"
import { gameLabel, HomeGameRow } from "./HomeGames"

// --- Diálogos para programar -----------------------------------------------------------

/** La fecha a programar trae solo su id: el diálogo necesita sus partidos, que salen
 * del fixture de su cuadro. */
const ScheduleRound = ({
  orgSlug,
  item,
  onClose,
}: {
  orgSlug: string
  item: HomeRoundToSchedule
  onClose: () => void
}) => {
  const { data } = useQuery(
    fixtureQueryOptions(orgSlug, item.tournament_id, item.group_id),
  )
  const round = data?.rounds.find((r) => r.id === item.round_id) ?? null
  return (
    <RoundScheduleDialog
      orgSlug={orgSlug}
      tournamentId={item.tournament_id}
      groupId={item.group_id}
      round={round}
      gameLabel={gameLabel}
      onClose={onClose}
    />
  )
}

/** Programar un partido o una fecha desde el Inicio. Devuelve con qué abrirlos y los
 * diálogos para renderizar una sola vez. */
export const useHomeScheduling = (orgSlug: string) => {
  const [game, setGame] = useState<TournamentGamePublic | null>(null)
  const [round, setRound] = useState<HomeRoundToSchedule | null>(null)
  const dialogs = (
    <>
      <GameScheduleDialog
        orgSlug={orgSlug}
        tournamentId={game?.tournament_id ?? ""}
        game={game}
        title={
          game
            ? `${gameLabel(game)} · ${game.tournament_name} · ${game.round_name}`
            : ""
        }
        onClose={() => setGame(null)}
      />
      {round && (
        <ScheduleRound
          orgSlug={orgSlug}
          item={round}
          onClose={() => setRound(null)}
        />
      )}
    </>
  )
  return { editGame: setGame, scheduleRound: setRound, dialogs }
}

// --- Atajos ------------------------------------------------------------------------------

type ShortcutPath =
  | "/$orgSlug/admin/torneos"
  | "/$orgSlug/admin/sedes"
  | "/$orgSlug/admin/miembros"

const Shortcut = ({
  icon: Icon,
  title,
  detail,
  count,
  urgent,
  onClick,
  orgSlug,
  to,
}: {
  icon: LucideIcon
  title: string
  detail: string
  count: number
  /** Si el contador es algo para hacer (amarillo) o solo informativo (gris). */
  urgent: boolean
  /** Con algo pendiente abre su lista; si no, lleva a `to`. */
  onClick?: () => void
  orgSlug: string
  to: ShortcutPath
}) => {
  const body = (
    <>
      <span className="hidden size-9 shrink-0 items-center justify-center rounded-lg bg-primary/12 text-primary min-[420px]:flex">
        <Icon className="size-[18px]" aria-hidden />
      </span>
      <span className="flex min-w-0 flex-1 flex-col text-left">
        <span className="text-sm font-semibold">{title}</span>
        <span className="line-clamp-2 text-xs text-muted-foreground">
          {detail}
        </span>
      </span>
      {count > 0 && (
        <span
          aria-hidden
          className={cn(
            "flex h-6 min-w-6 shrink-0 items-center justify-center rounded-full px-1.5 text-xs font-bold tabular",
            urgent
              ? "bg-warning text-foreground dark:text-background"
              : "bg-muted text-muted-foreground",
          )}
        >
          {count}
        </span>
      )}
    </>
  )
  const className =
    "flex min-h-16 w-full items-center gap-3 rounded-lg border bg-card px-3.5 py-3 transition-[border-color,transform] duration-150 hover:border-primary/60 active:scale-[0.98] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50 motion-reduce:transition-none"
  const label = count > 0 ? `${title}: ${count}` : title
  return (
    <li>
      {onClick ? (
        <button
          type="button"
          onClick={onClick}
          className={className}
          aria-label={label}
        >
          {body}
        </button>
      ) : (
        <Link
          to={to}
          params={{ orgSlug }}
          className={className}
          aria-label={label}
        >
          {body}
        </Link>
      )}
    </li>
  )
}

const PendingGamesDialog = ({
  open,
  onOpenChange,
  title,
  description,
  games,
  action,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description: string
  games: TournamentGamePublic[]
  action: (game: TournamentGamePublic) => ReactNode
}) => (
  <Dialog open={open} onOpenChange={onOpenChange}>
    <DialogContent className="gap-0 p-0 sm:max-w-xl">
      <DialogHeader className="p-5 pb-3">
        <DialogTitle>{title}</DialogTitle>
        <DialogDescription>{description}</DialogDescription>
      </DialogHeader>
      <ul className="max-h-[60vh] overflow-y-auto pb-2">
        {games.map((game) => (
          <HomeGameRow key={game.id} game={game} withDay>
            {action(game)}
          </HomeGameRow>
        ))}
      </ul>
    </DialogContent>
  </Dialog>
)

const RoundsDialog = ({
  open,
  onOpenChange,
  rounds,
  onSchedule,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  rounds: HomeRoundToSchedule[]
  onSchedule: (round: HomeRoundToSchedule) => void
}) => (
  <Dialog open={open} onOpenChange={onOpenChange}>
    <DialogContent className="gap-0 p-0 sm:max-w-xl">
      <DialogHeader className="p-5 pb-3">
        <DialogTitle>Fechas para programar</DialogTitle>
        <DialogDescription>
          La próxima fecha de cada cuadro que todavía tiene partidos sin día.
        </DialogDescription>
      </DialogHeader>
      <ul className="max-h-[60vh] overflow-y-auto pb-2">
        {rounds.map((round) => (
          <li
            key={round.round_id}
            className="flex items-center gap-3 border-t px-4 py-2.5"
          >
            <span className="flex min-w-0 flex-1 flex-col gap-0.5">
              <span className="text-sm font-medium">
                {round.tournament_name} · {round.round_name}
              </span>
              <span className="text-xs text-muted-foreground">
                {round.stage_name === round.group_name
                  ? round.group_name
                  : `${round.stage_name} · ${round.group_name}`}{" "}
                · {gamesCount(round.games)} sin día
              </span>
            </span>
            <Button
              size="sm"
              variant="outline"
              onClick={() => onSchedule(round)}
              aria-label={`Programar ${round.tournament_name} · ${round.round_name}`}
            >
              Programar
            </Button>
          </li>
        ))}
      </ul>
    </DialogContent>
  </Dialog>
)

/** Lo que falta para cada partido: planillero, sede o los dos. */
const missing = (game: TournamentGamePublic) =>
  [
    game.scorekeeper_user_id ? null : "planillero",
    game.venue_id ? null : "sede",
  ]
    .filter(Boolean)
    .join(" y ")

/** Los atajos del administrador: cada uno con lo que tiene pendiente. */
export const Shortcuts = ({
  orgSlug,
  pending,
  editGame,
  scheduleRound,
}: {
  orgSlug: string
  pending: HomePending
  editGame: (game: TournamentGamePublic) => void
  scheduleRound: (round: HomeRoundToSchedule) => void
}) => {
  const [open, setOpen] = useState<"results" | "rounds" | "assign" | null>(null)
  const results = pending.results_missing
  const rounds = pending.rounds_to_schedule
  const assign = [
    ...new Map(
      [...pending.without_scorekeeper, ...pending.without_venue].map((g) => [
        g.id,
        g,
      ]),
    ).values(),
  ].sort((a, b) => (a.scheduled_at ?? "").localeCompare(b.scheduled_at ?? ""))
  const close = (next: boolean) => !next && setOpen(null)

  return (
    <nav aria-label="Atajos">
      <ul className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
        <Shortcut
          icon={ClipboardPen}
          title="Cargar resultados"
          detail={
            results.length
              ? `${gamesCount(results.length)} ya jugados`
              : "Al día"
          }
          count={results.length}
          urgent
          onClick={results.length ? () => setOpen("results") : undefined}
          orgSlug={orgSlug}
          to="/$orgSlug/admin/torneos"
        />
        <Shortcut
          icon={CalendarClock}
          title="Programar"
          detail={
            rounds.length
              ? `${rounds[0].round_name} · ${gamesCount(rounds[0].games)}`
              : "Todo programado"
          }
          count={rounds.length}
          urgent
          onClick={
            rounds.length === 1
              ? () => scheduleRound(rounds[0])
              : rounds.length
                ? () => setOpen("rounds")
                : undefined
          }
          orgSlug={orgSlug}
          to="/$orgSlug/admin/torneos"
        />
        <Shortcut
          icon={UserRoundCog}
          title="Planilleros"
          detail={
            assign.length
              ? `Falta en ${gamesCount(assign.length)}`
              : "Completos por 14 días"
          }
          count={assign.length}
          urgent
          onClick={assign.length ? () => setOpen("assign") : undefined}
          orgSlug={orgSlug}
          to="/$orgSlug/admin/sedes"
        />
        <Shortcut
          icon={MailPlus}
          title="Invitar"
          detail={
            pending.invitations_pending
              ? `${pending.invitations_pending} sin aceptar`
              : "Planilleros, delegados, árbitros"
          }
          count={pending.invitations_pending}
          urgent={false}
          orgSlug={orgSlug}
          to="/$orgSlug/admin/miembros"
        />
      </ul>

      <PendingGamesDialog
        open={open === "results"}
        onOpenChange={close}
        title="Partidos sin resultado"
        description="Ya pasó su horario y no tienen resultado cargado."
        games={results}
        action={(game) => (
          <GameResultButton
            game={game}
            label={gameLabel(game)}
            orgSlug={orgSlug}
            tournamentId={game.tournament_id}
            isAdmin
          />
        )}
      />
      <RoundsDialog
        open={open === "rounds"}
        onOpenChange={close}
        rounds={rounds}
        onSchedule={(round) => {
          setOpen(null)
          scheduleRound(round)
        }}
      />
      <PendingGamesDialog
        open={open === "assign"}
        onOpenChange={close}
        title="Planilleros y sedes"
        description="Partidos de los próximos 14 días a los que les falta planillero o sede."
        games={assign}
        action={(game) => (
          <Button
            size="sm"
            variant="outline"
            onClick={() => {
              setOpen(null)
              editGame(game)
            }}
            aria-label={`Completar ${gameLabel(game)}, ${formatGameDate(game.scheduled_at)}`}
          >
            Falta {missing(game)}
          </Button>
        )}
      />
    </nav>
  )
}
