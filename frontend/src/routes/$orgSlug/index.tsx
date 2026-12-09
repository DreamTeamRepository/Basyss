import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"

import type { PublicTournament } from "@/client"
import { FollowingSection } from "@/components/Public/Following"
import { publicOrganizationQueryOptions } from "@/components/Public/queries"
import { Skeleton } from "@/components/ui/skeleton"

export const Route = createFileRoute("/$orgSlug/")({
  component: PublicHome,
})

/** El inicio público de la organización: sus torneos. */
function PublicHome() {
  const { orgSlug } = Route.useParams()
  const { data, isPending } = useQuery(publicOrganizationQueryOptions(orgSlug))
  if (isPending) return <Skeleton className="h-40 w-full" />
  if (!data) return null
  // E10.4: los torneos por temporada, la más nueva primero; las demás, más abajo.
  const bySeason = new Map<
    string,
    {
      key: string
      name: string
      start: string
      tournaments: PublicTournament[]
    }
  >()
  for (const t of data.tournaments) {
    const key = t.season_id ?? t.season_name
    const season = bySeason.get(key) ?? {
      key,
      name: t.season_name,
      start: t.season_starts_on ?? "",
      tournaments: [],
    }
    season.tournaments.push(t)
    bySeason.set(key, season)
  }
  const seasons = [...bySeason.values()].sort((a, b) =>
    b.start.localeCompare(a.start),
  )
  return (
    <div className="flex flex-col gap-4">
      <FollowingSection orgSlug={orgSlug} organization={data} />
      {data.live_games && data.live_games.length > 0 && (
        <section aria-label="En vivo" className="flex flex-col gap-2">
          <h2 className="text-lg font-semibold text-destructive">En vivo</h2>
          <ul className="grid gap-2 sm:grid-cols-2">
            {data.live_games.map((g) => (
              <li key={g.id}>
                <Link
                  to="/$orgSlug/torneos/$tournamentId/partidos/$gameId"
                  params={{
                    orgSlug,
                    tournamentId: g.tournament_id,
                    gameId: g.id,
                  }}
                  className="flex items-center justify-between gap-3 rounded-lg border bg-card p-3 hover:bg-accent"
                >
                  <span className="min-w-0 truncate">
                    {g.home} <span className="text-muted-foreground">vs.</span>{" "}
                    {g.away}
                  </span>
                  <span className="shrink-0 font-semibold tabular">
                    {g.home_score ?? 0} a {g.away_score ?? 0}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
      <h1 className="text-2xl font-bold tracking-tight">Torneos</h1>
      {seasons.length === 0 ? (
        <p className="text-muted-foreground">Todavía no hay torneos.</p>
      ) : (
        <>
          <TournamentList
            orgSlug={orgSlug}
            tournaments={seasons[0].tournaments}
            label="Torneos"
          />
          {seasons.length > 1 && (
            <section
              aria-label="Temporadas anteriores"
              className="flex flex-col gap-4"
            >
              <h2 className="text-lg font-semibold">Temporadas anteriores</h2>
              {seasons.slice(1).map((season) => (
                <div key={season.key} className="flex flex-col gap-2">
                  <h3 className="font-medium text-muted-foreground">
                    {season.name}
                  </h3>
                  <TournamentList
                    orgSlug={orgSlug}
                    tournaments={season.tournaments}
                    label={`Torneos de ${season.name}`}
                  />
                </div>
              ))}
            </section>
          )}
        </>
      )}
    </div>
  )
}

function TournamentList({
  orgSlug,
  tournaments,
  label,
}: {
  orgSlug: string
  tournaments: PublicTournament[]
  label: string
}) {
  return (
    <ul aria-label={label} className="grid gap-3 sm:grid-cols-2">
      {tournaments.map((t) => (
        <li key={t.id}>
          <Link
            to="/$orgSlug/torneos/$tournamentId"
            params={{ orgSlug, tournamentId: t.id }}
            className="flex flex-col rounded-lg border bg-card p-4 transition-colors hover:bg-accent"
          >
            <span className="font-semibold">{t.name}</span>
            <span className="text-sm text-muted-foreground">
              {t.category_name} · {t.season_name}
            </span>
          </Link>
        </li>
      ))}
    </ul>
  )
}
