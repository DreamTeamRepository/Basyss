import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { PublicService } from "@/client"
import { FollowButton } from "@/components/Public/FollowButton"
import { PlayerPageLink } from "@/components/Public/PlayerPageLink"
import PublicGameRow from "@/components/Public/PublicGameRow"
import { publicKey } from "@/components/Public/queries"
import ShotMap from "@/components/Public/ShotMap"
import TeamCrest from "@/components/Public/TeamCrest"
import { Skeleton } from "@/components/ui/skeleton"
import { useFavorites } from "@/hooks/useFavorites"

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
  const path = {
    org_slug: orgSlug,
    tournament_id: tournamentId,
    registration_id: registrationId,
  }
  const advanced = useQuery({
    queryKey: [...publicKey(orgSlug), tournamentId, "advanced", registrationId],
    queryFn: async () =>
      (await PublicService.readPublicTeamAdvanced({ path })).data,
  })
  const favorites = useFavorites(orgSlug)
  const shots = useQuery({
    queryKey: [...publicKey(orgSlug), tournamentId, "shots", registrationId],
    queryFn: async () =>
      (await PublicService.readPublicTeamShots({ path })).data,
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
      <div className="flex items-center gap-4">
        <TeamCrest
          name={data.name}
          shortName={data.short_name}
          brand={data.brand}
          size="lg"
        />
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold tracking-tight">{data.name}</h1>
          {data.points !== null && (
            <p className="text-muted-foreground">
              {data.points} puntos en el torneo
            </p>
          )}
        </div>
        {/* Favoritos (E13.5): se sigue el equipo, no la inscripción. */}
        <FollowButton
          name={data.name}
          following={favorites.followsTeam(data.team_id)}
          onToggle={() =>
            favorites.toggleTeam({
              id: data.team_id,
              name: data.name,
              tournamentId,
              registrationId: data.registration_id,
            })
          }
        />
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
                <PlayerPageLink
                  orgSlug={orgSlug}
                  tournamentId={tournamentId}
                  personId={p.person_id}
                  hidden={p.profile_hidden}
                >
                  {p.name}
                </PlayerPageLink>
              ) : (
                p.name
              )}
            </li>
          ))}
        </ul>
      </section>
      {/* Sin partidos jugada a jugada el servidor no manda sección (E10.2). */}
      {advanced.data?.lineups && (
        <section
          aria-label="Estadísticas avanzadas"
          className="flex flex-col gap-2"
        >
          <h2 className="text-lg font-semibold">Estadísticas avanzadas</h2>
          <p className="text-sm text-muted-foreground">
            De {advanced.data.games}{" "}
            {advanced.data.games === 1
              ? "partido cargado"
              : "partidos cargados"}{" "}
            jugada a jugada: {advanced.data.possessions} posesiones
            {advanced.data.efficiency !== null &&
              ` · ${advanced.data.efficiency} puntos cada 100 posesiones`}
          </p>
          <ul
            aria-label="Quintetos"
            className="flex flex-col divide-y rounded-lg border bg-card text-sm"
          >
            {advanced.data.lineups.map((lineup) => (
              <li
                key={lineup.players.join()}
                className="flex justify-between gap-3 px-3 py-2"
              >
                <span className="min-w-0">{lineup.players.join(", ")}</span>
                <span className="shrink-0 tabular">
                  {lineup.minutes} min ·{" "}
                  {lineup.plus_minus > 0
                    ? `+${lineup.plus_minus}`
                    : lineup.plus_minus}
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}
      <ShotMap shots={shots.data ?? []} label={data.name} />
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
