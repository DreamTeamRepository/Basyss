import { Link, useParams } from "@tanstack/react-router"
import {
  CalendarClock,
  ClipboardList,
  ClipboardPen,
  Tablet,
  TriangleAlert,
} from "lucide-react"
import { useState } from "react"

import type { ConflictKind, GamePublic } from "@/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { formatGameDate, isScheduled } from "@/lib/schedule"
import { cn } from "@/lib/utils"
import GameResultDialog, { STATUS_LABELS } from "./GameResultDialog"
import GameSheetDialog from "./GameSheetDialog"

/** El texto de los avisos: el tono de `warning` mezclado con el texto, para que se lea
 * sobre blanco (como el badge de pendiente). */
export const WARNING_TEXT =
  "text-[color-mix(in_oklch,var(--warning)_55%,var(--foreground))] dark:text-warning"

/** Los avisos de un partido (no bloquean): sede, equipo, árbitro o planillero. */
export const GameWarnings = ({
  game,
  kinds,
  className,
}: {
  game: GamePublic
  /** Solo estos avisos (por ejemplo, los que le importan a un árbitro). */
  kinds?: ConflictKind[]
  className?: string
}) => {
  const warnings = (game.warnings ?? []).filter(
    (warning) => !kinds || kinds.includes(warning.kind),
  )
  if (warnings.length === 0) return null
  return (
    <ul
      aria-label="Avisos"
      className={cn(
        "flex flex-col gap-1 rounded-md bg-warning/12 px-2 py-1.5 text-xs",
        WARNING_TEXT,
        className,
      )}
    >
      {warnings.map((warning) => (
        <li
          key={`${warning.kind}-${warning.other_game_id}`}
          className="flex gap-1.5"
        >
          <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden />
          <span className="min-w-0 break-words">{warning.message}</span>
        </li>
      ))}
    </ul>
  )
}

/** "Juan Silbato, Laura Pito". */
export const refereesLabel = (game: GamePublic) =>
  (game.referees ?? []).map((referee) => referee.name).join(", ")

/**
 * La programación de un partido en dos líneas chicas: día, hora y sede; árbitros y
 * planillero. "Sin programar" si no tiene nada.
 */
export const GameScheduleText = ({ game }: { game: GamePublic }) => {
  if (!isScheduled(game)) {
    return <span className="text-muted-foreground">Sin programar</span>
  }
  const when = formatGameDate(game.scheduled_at) ?? "Sin día"
  const referees = refereesLabel(game)
  return (
    <span className="flex min-w-0 flex-col text-muted-foreground">
      <span className="break-words">
        <span className="font-medium text-foreground tabular">{when}</span>
        {" · "}
        {game.venue_name ?? "Sin sede"}
      </span>
      {(referees || game.scorekeeper_name) && (
        <span className="break-words">
          {referees && <>Árbitros: {referees}</>}
          {referees && game.scorekeeper_name && " · "}
          {game.scorekeeper_name && <>Planillero: {game.scorekeeper_name}</>}
        </span>
      )}
    </span>
  )
}

/** El resultado y el estado de un partido: "78 a 71 · Finalizado", "W.O.". Nada si
 * está programado y sin resultado. */
export const GameResultText = ({ game }: { game: GamePublic }) => {
  if (game.status === "scheduled" && game.home_score == null) return null
  const detail =
    game.outcome === "forfeit"
      ? " (W.O.)"
      : game.outcome === "default_loss"
        ? " (por default)"
        : ""
  return (
    <span className="flex flex-wrap items-center gap-1.5">
      {game.home_score != null && game.away_score != null && (
        <span className="font-semibold text-foreground tabular">
          {game.home_score} a {game.away_score}
          {detail}
        </span>
      )}
      <Badge variant={game.status === "live" ? "default" : "secondary"}>
        {STATUS_LABELS[game.status]}
      </Badge>
    </span>
  )
}

/** Abre la alineación y la planilla del partido (E6.1 y E6.2), y la mesa para cargarlo
 * jugada a jugada (E7.5) mientras no terminó. */
export const GameSheetButton = ({
  game,
  label,
  orgSlug,
  tournamentId,
}: {
  game: GamePublic
  label: string
  orgSlug: string
  tournamentId: string
}) => {
  const [open, setOpen] = useState(false)
  if (!game.home.registration_id || !game.away.registration_id) return null
  return (
    <>
      <Button
        variant="ghost"
        size="sm"
        className="-my-1.5 h-9 shrink-0 px-2.5 text-xs sm:-my-1 sm:h-8 sm:px-2"
        aria-label={`Planilla de ${label}`}
        onClick={() => setOpen(true)}
      >
        <ClipboardList aria-hidden />
        <span className="hidden sm:inline">Planilla</span>
      </Button>
      {(game.status === "scheduled" || game.status === "live") && (
        <Button
          asChild
          variant="ghost"
          size="sm"
          className="-my-1.5 h-9 shrink-0 px-2.5 text-xs sm:-my-1 sm:h-8 sm:px-2"
        >
          <Link
            to="/mesa/$orgSlug/$tournamentId/$gameId"
            params={{ orgSlug, tournamentId, gameId: game.id }}
            aria-label={`Mesa de ${label}`}
          >
            <Tablet aria-hidden />
            <span className="hidden sm:inline">Mesa</span>
          </Link>
        </Button>
      )}
      <GameSheetDialog
        orgSlug={orgSlug}
        tournamentId={tournamentId}
        game={open ? game : null}
        title={label}
        onClose={() => setOpen(false)}
      />
    </>
  )
}

/** El botón "Resultado" con su diálogo, para un partido de un torneo. */
export const GameResultButton = ({
  game,
  label,
  orgSlug,
  tournamentId,
  isAdmin,
  className,
}: {
  game: GamePublic
  label: string
  orgSlug: string
  tournamentId: string
  isAdmin: boolean
  className?: string
}) => {
  const [open, setOpen] = useState(false)
  return (
    <>
      <Button
        variant="ghost"
        size="sm"
        className={cn(
          "-my-1.5 h-9 shrink-0 px-2.5 text-xs sm:-my-1 sm:h-8 sm:px-2",
          className,
        )}
        aria-label={`Resultado de ${label}`}
        onClick={() => setOpen(true)}
      >
        <ClipboardPen aria-hidden />
        <span className="hidden sm:inline">Resultado</span>
      </Button>
      <GameResultDialog
        orgSlug={orgSlug}
        tournamentId={tournamentId}
        game={open ? game : null}
        title={label}
        isAdmin={isAdmin}
        onClose={() => setOpen(false)}
      />
    </>
  )
}

interface GameScheduleProps {
  game: GamePublic
  /** Para el lector de pantalla: "MKT vs. TyG". */
  label: string
  onEdit?: (game: GamePublic) => void
  className?: string
}

/** La programación de un partido, con su resultado y estado, los botones para cargar
 * el resultado y editar la programación (administrador) y sus avisos. */
const GameSchedule = ({
  game,
  label,
  onEdit,
  className,
}: GameScheduleProps) => {
  const { orgSlug, tournamentId } = useParams({ strict: false })
  return (
    <div className={cn("flex flex-col gap-1.5 text-xs", className)}>
      <GameResultText game={game} />
      <div className="flex items-start justify-between gap-2">
        <GameScheduleText game={game} />
        {onEdit && (
          <span className="-mr-2 flex shrink-0">
            {orgSlug && tournamentId && (
              <>
                <GameSheetButton
                  game={game}
                  label={label}
                  orgSlug={orgSlug}
                  tournamentId={tournamentId}
                />
                <GameResultButton
                  game={game}
                  label={label}
                  orgSlug={orgSlug}
                  tournamentId={tournamentId}
                  isAdmin
                />
              </>
            )}
            {game.status !== "final" && game.status !== "closed" && (
              <Button
                variant="ghost"
                size="sm"
                className="-my-1.5 h-9 shrink-0 px-2.5 text-xs sm:-my-1 sm:h-8 sm:px-2"
                aria-label={`Programar ${label}`}
                onClick={() => onEdit(game)}
              >
                <CalendarClock aria-hidden />
                <span className="hidden sm:inline">
                  {isScheduled(game) ? "Editar" : "Programar"}
                </span>
              </Button>
            )}
          </span>
        )}
      </div>
      <GameWarnings game={game} />
    </div>
  )
}

export default GameSchedule
