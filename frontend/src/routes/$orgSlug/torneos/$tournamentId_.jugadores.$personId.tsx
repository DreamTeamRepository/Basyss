import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"

import { PublicService } from "@/client"
import { publicKey } from "@/components/Public/queries"
import ShotMap from "@/components/Public/ShotMap"
import { Skeleton } from "@/components/ui/skeleton"

export const Route = createFileRoute(
  "/$orgSlug/torneos/$tournamentId_/jugadores/$personId",
)({
  component: PublicPlayerPage,
})

/** El jugador en el torneo (E6.6): totales, promedios y la valoración explicada. */
function PublicPlayerPage() {
  const { orgSlug, tournamentId, personId } = Route.useParams()
  const { data, isPending, isError } = useQuery({
    queryKey: [...publicKey(orgSlug), tournamentId, "player", personId],
    queryFn: async () =>
      (
        await PublicService.readPublicPlayer({
          path: {
            org_slug: orgSlug,
            tournament_id: tournamentId,
            person_id: personId,
          },
        })
      ).data,
    retry: false,
  })
  const shots = useQuery({
    queryKey: [...publicKey(orgSlug), tournamentId, "player-shots", personId],
    queryFn: async () =>
      (
        await PublicService.readPublicPlayerShots({
          path: {
            org_slug: orgSlug,
            tournament_id: tournamentId,
            person_id: personId,
          },
        })
      ).data,
  })
  if (isPending) return <Skeleton className="h-48 w-full" />
  if (isError || !data)
    return (
      <p className="text-muted-foreground">
        Este jugador todavía no tiene partidos en el torneo.
      </p>
    )
  const per = (total: number) =>
    data.games > 0 ? (total / data.games).toFixed(1) : "0"
  const stats: Array<[string, number]> = [
    ["Puntos", data.points],
    ["Rebotes", data.rebounds],
    ["Asistencias", data.assists],
    ["Robos", data.steals],
    ["Tapas", data.blocks],
    ["Valoración", data.efficiency],
  ]
  return (
    <div className="flex flex-col gap-6">
      <Link
        to="/$orgSlug/torneos/$tournamentId/equipos/$registrationId"
        params={{
          orgSlug,
          tournamentId,
          registrationId: data.registration_id,
        }}
        className="text-sm text-muted-foreground hover:underline"
      >
        ← {data.team_name}
      </Link>
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{data.name}</h1>
        <p className="text-muted-foreground">
          {data.team_name} · {data.games}{" "}
          {data.games === 1 ? "partido" : "partidos"}
        </p>
      </div>
      <section
        aria-label="Estadísticas"
        className="grid grid-cols-2 gap-3 sm:grid-cols-3"
      >
        {stats.map(([label, total]) => (
          <div key={label} className="rounded-lg border bg-card p-3">
            <p className="text-sm text-muted-foreground">{label}</p>
            <p className="text-xl font-semibold tabular">{per(total)}</p>
            <p className="text-xs text-muted-foreground">
              {total} en total · por partido
            </p>
          </div>
        ))}
      </section>
      <ShotMap shots={shots.data ?? []} label={data.name} />
      <p className="text-sm text-muted-foreground">
        {data.efficiency_explained}. Promedio:{" "}
        {data.efficiency_average.toFixed(1)}.
      </p>
    </div>
  )
}
