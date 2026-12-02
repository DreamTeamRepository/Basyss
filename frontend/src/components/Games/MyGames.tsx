import { useQuery } from "@tanstack/react-query"
import { Link as RouterLink } from "@tanstack/react-router"
import { ChevronRight } from "lucide-react"

import type { GameRole, TournamentGamePublic } from "@/client"
import { Badge } from "@/components/ui/badge"
import { Skeleton } from "@/components/ui/skeleton"
import { formatLongDay, groupByDay, localParts } from "@/lib/schedule"
import {
  GameResultButton,
  GameResultText,
  GameSheetButton,
  GameWarnings,
} from "./GameSchedule"
import { myGamesQueryOptions } from "./queries"

const ROLE_LABELS: Record<GameRole, string> = {
  referee: "Árbitro",
  scorekeeper: "Planillero",
}

const MyGameRow = ({
  orgSlug,
  game,
}: {
  orgSlug: string
  game: TournamentGamePublic
}) => {
  const time = game.scheduled_at ? localParts(game.scheduled_at).time : null
  const place =
    game.group_name === game.stage_name
      ? game.group_name
      : `${game.group_name} · ${game.stage_name}`
  return (
    <li className="flex flex-col gap-1.5">
      <RouterLink
        to="/$orgSlug/admin/torneos/$tournamentId/fixture"
        params={{ orgSlug, tournamentId: game.tournament_id }}
        aria-label={`${game.home.label} vs. ${game.away.label}, ${game.tournament_name}`}
        className="flex min-h-11 items-start gap-3 px-3 py-2.5 hover:bg-accent/50 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
      >
        <span className="w-11 shrink-0 pt-px text-sm font-semibold tabular">
          {time ?? <span className="text-muted-foreground">--:--</span>}
        </span>
        <span className="flex min-w-0 flex-1 flex-col gap-0.5">
          <span className="text-sm font-medium break-words">
            {game.home.label}{" "}
            <span className="font-normal text-muted-foreground">vs.</span>{" "}
            {game.away.label}
          </span>
          <span className="text-xs text-muted-foreground break-words">
            {game.tournament_name} · {place} · {game.round_name} ·{" "}
            {game.venue_name ?? "Sin sede"}
          </span>
          <span className="flex flex-wrap gap-1 pt-0.5">
            {game.my_roles?.map((role) => (
              <Badge key={role} variant="secondary">
                {ROLE_LABELS[role]}
              </Badge>
            ))}
          </span>
        </span>
        <ChevronRight
          className="mt-0.5 size-4 shrink-0 text-muted-foreground"
          aria-hidden
        />
      </RouterLink>
      {(game.status !== "scheduled" ||
        game.my_roles?.includes("scorekeeper")) && (
        <div className="mx-3 flex items-center justify-between gap-2 text-xs">
          <GameResultText game={game} />
          {game.my_roles?.includes("scorekeeper") &&
            game.status !== "closed" && (
              <span className="ml-auto flex">
                <GameSheetButton
                  game={game}
                  label={`${game.home.label} vs. ${game.away.label}`}
                  orgSlug={orgSlug}
                  tournamentId={game.tournament_id}
                />
                <GameResultButton
                  game={game}
                  label={`${game.home.label} vs. ${game.away.label}`}
                  orgSlug={orgSlug}
                  tournamentId={game.tournament_id}
                  isAdmin={false}
                />
              </span>
            )}
        </div>
      )}
      <GameWarnings
        game={game}
        kinds={["referee_overlap", "scorekeeper_overlap"]}
        className="mx-3 mb-2.5"
      />
    </li>
  )
}

/** Para árbitros y planilleros: los partidos que tienen asignados, por día. */
const MyGames = ({ orgSlug }: { orgSlug: string }) => {
  const { data, isPending } = useQuery(myGamesQueryOptions(orgSlug))
  const { days, unscheduled } = groupByDay(data?.data ?? [])
  const sections: Array<[string, TournamentGamePublic[]]> = [
    ...days.map(
      ([day, games]) =>
        [formatLongDay(day), games] as [string, TournamentGamePublic[]],
    ),
    ...(unscheduled.length
      ? [["Sin día", unscheduled] as [string, TournamentGamePublic[]]]
      : []),
  ]

  return (
    <section aria-labelledby="my-games-title" className="flex flex-col gap-3">
      <div>
        <h2 id="my-games-title" className="text-base font-semibold">
          Tus partidos
        </h2>
        <p className="text-sm text-muted-foreground">
          Los partidos que tenés asignados como árbitro o planillero. Hora de
          Argentina.
        </p>
      </div>
      {isPending ? (
        <Skeleton className="h-24 w-full" />
      ) : sections.length === 0 ? (
        <p className="rounded-lg border border-dashed px-4 py-8 text-center text-sm text-muted-foreground">
          Todavía no tenés partidos asignados.
        </p>
      ) : (
        sections.map(([title, games]) => (
          <section
            key={title}
            aria-label={title}
            className="flex flex-col gap-2"
          >
            <h3 className="text-sm font-semibold">{title}</h3>
            <ul className="divide-y rounded-lg border bg-card">
              {games.map((game) => (
                <MyGameRow key={game.id} orgSlug={orgSlug} game={game} />
              ))}
            </ul>
          </section>
        ))
      )}
    </section>
  )
}

export default MyGames
