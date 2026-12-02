import { CalendarClock, TriangleAlert } from "lucide-react"

import type { ConflictKind, GamePublic } from "@/client"
import { Button } from "@/components/ui/button"
import { formatGameDate, isScheduled } from "@/lib/schedule"
import { cn } from "@/lib/utils"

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

interface GameScheduleProps {
  game: GamePublic
  /** Para el lector de pantalla: "MKT vs. TyG". */
  label: string
  onEdit?: (game: GamePublic) => void
  className?: string
}

/** La programación de un partido, con el botón para editarla (administrador) y sus
 * avisos. */
const GameSchedule = ({
  game,
  label,
  onEdit,
  className,
}: GameScheduleProps) => (
  <div className={cn("flex flex-col gap-1.5 text-xs", className)}>
    <div className="flex items-start justify-between gap-2">
      <GameScheduleText game={game} />
      {onEdit && (
        <Button
          variant="ghost"
          size="sm"
          className="-my-1.5 -mr-2 h-9 shrink-0 px-2.5 text-xs sm:-my-1 sm:h-8 sm:px-2"
          aria-label={`Programar ${label}`}
          onClick={() => onEdit(game)}
        >
          <CalendarClock aria-hidden />
          <span className="hidden sm:inline">
            {isScheduled(game) ? "Editar" : "Programar"}
          </span>
        </Button>
      )}
    </div>
    <GameWarnings game={game} />
  </div>
)

export default GameSchedule
