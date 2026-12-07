import { Link } from "@tanstack/react-router"

import type { PublicGame } from "@/client"
import { STATUS_LABELS } from "@/components/Games/GameResultDialog"
import { formatGameDate } from "@/lib/schedule"
import TeamCrest from "./TeamCrest"

/** Un partido en el fixture público: equipos, resultado o día y hora. */
const PublicGameRow = ({
  game,
  orgSlug,
  tournamentId,
}: {
  game: PublicGame
  orgSlug: string
  tournamentId: string
}) => {
  const played = game.home_score !== null && game.away_score !== null
  const label = `${game.home} vs. ${game.away}`
  return (
    <li aria-label={label}>
      <Link
        to="/$orgSlug/torneos/$tournamentId/partidos/$gameId"
        params={{ orgSlug, tournamentId, gameId: game.id }}
        className="flex items-center justify-between gap-3 rounded-md px-3 py-2 text-sm hover:bg-accent"
      >
        <span className="min-w-0 flex-1 truncate">
          <TeamCrest
            name={game.home}
            brand={game.home_brand}
            size="sm"
            className="mr-1.5 align-middle"
          />
          {game.home} <span className="text-muted-foreground">vs.</span>{" "}
          <TeamCrest
            name={game.away}
            brand={game.away_brand}
            size="sm"
            className="mr-1.5 align-middle"
          />
          {game.away}
        </span>
        {played ? (
          <span className="shrink-0 font-semibold tabular">
            {game.home_score} a {game.away_score}
          </span>
        ) : (
          <span className="shrink-0 text-xs text-muted-foreground">
            {formatGameDate(game.scheduled_at) ?? STATUS_LABELS[game.status]}
          </span>
        )}
      </Link>
    </li>
  )
}

export default PublicGameRow
