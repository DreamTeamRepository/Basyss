import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"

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
  return (
    <div className="flex flex-col gap-4">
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
      {data.tournaments.length === 0 ? (
        <p className="text-muted-foreground">Todavía no hay torneos.</p>
      ) : (
        <ul aria-label="Torneos" className="grid gap-3 sm:grid-cols-2">
          {data.tournaments.map((t) => (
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
      )}
    </div>
  )
}
