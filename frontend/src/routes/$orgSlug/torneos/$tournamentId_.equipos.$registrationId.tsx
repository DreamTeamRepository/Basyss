import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"

import { PublicService } from "@/client"
import PublicGameRow from "@/components/Public/PublicGameRow"
import { publicKey } from "@/components/Public/queries"
import { Skeleton } from "@/components/ui/skeleton"

export const Route = createFileRoute(
  "/$orgSlug/torneos/$tournamentId_/equipos/$registrationId",
)({
  component: PublicTeamPage,
})

/** El equipo en el torneo (E6.6): plantel, partidos y puntos. Los menores, con nombre e
 * inicial y sin foto. */
function PublicTeamPage() {
  const { orgSlug, tournamentId, registrationId } = Route.useParams()
  const { data, isPending } = useQuery({
    queryKey: [...publicKey(orgSlug), tournamentId, "team", registrationId],
    queryFn: async () =>
      (
        await PublicService.readPublicTeam({
          path: {
            org_slug: orgSlug,
            tournament_id: tournamentId,
            registration_id: registrationId,
          },
        })
      ).data,
  })
  if (isPending) return <Skeleton className="h-48 w-full" />
  if (!data) return null
  return (
    <div className="flex flex-col gap-6">
      <Link
        to="/$orgSlug/torneos/$tournamentId"
        params={{ orgSlug, tournamentId }}
        className="text-sm text-muted-foreground hover:underline"
      >
        ← Volver al torneo
      </Link>
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{data.name}</h1>
        {data.points !== null && (
          <p className="text-muted-foreground">
            {data.points} puntos en el torneo
          </p>
        )}
      </div>
      <section aria-label="Plantel" className="flex flex-col gap-2">
        <h2 className="text-lg font-semibold">Plantel</h2>
        <ul className="grid gap-1 sm:grid-cols-2">
          {data.players.map((p) => (
            <li key={p.person_id} className="text-sm">
              <span className="tabular text-muted-foreground">
                {p.jersey_number ?? "–"}
              </span>{" "}
              {data.player_stats ? (
                <Link
                  to="/$orgSlug/torneos/$tournamentId/jugadores/$personId"
                  params={{ orgSlug, tournamentId, personId: p.person_id }}
                  className="hover:underline"
                >
                  {p.name}
                </Link>
              ) : (
                p.name
              )}
            </li>
          ))}
        </ul>
      </section>
      <section aria-label="Partidos del equipo" className="flex flex-col gap-2">
        <h2 className="text-lg font-semibold">Partidos</h2>
        <ul className="rounded-lg border bg-card">
          {data.games.map((game) => (
            <PublicGameRow
              key={game.id}
              game={game}
              orgSlug={orgSlug}
              tournamentId={tournamentId}
            />
          ))}
        </ul>
      </section>
    </div>
  )
}
