import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { useState } from "react"

import { type PublicGame, PublicService, type SponsorPublic } from "@/client"
import { PlayerLinePlacaButton } from "@/components/Placas"
import { lineSide } from "@/components/Placas/PlayerLinePlaca"
import { AchievementCards } from "@/components/Public/Achievements"
import { FollowButton } from "@/components/Public/FollowButton"
import {
  publicKey,
  publicTournamentQueryOptions,
} from "@/components/Public/queries"
import { SeasonSummarySection } from "@/components/Public/SeasonSummary"
import ShotMap from "@/components/Public/ShotMap"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import { useFavorites } from "@/hooks/useFavorites"

export const Route = createFileRoute(
  "/$orgSlug/torneos/$tournamentId_/jugadores/$personId",
)({
  component: PublicPlayerPage,
})

/** "Fecha 3 · vs. Tiro Federal · 74-68": el partido visto desde el equipo del jugador. */
const gameLabel = (game: PublicGame, teamName: string) => {
  const home = game.home === teamName
  const rival = home ? game.away : game.home
  const own = home ? game.home_score : game.away_score
  const other = home ? game.away_score : game.home_score
  return `${game.round_name} · vs. ${rival} · ${own}-${other}`
}

/** La placa de la línea del jugador en uno de sus partidos con planilla (E11.6): se
 * elige el partido (por defecto, el último) y se arma desde su planilla pública. */
function PlayerPlacaSection({
  orgSlug,
  tournamentId,
  personId,
  teamName,
  tournamentName,
  sponsor,
  games,
}: {
  orgSlug: string
  tournamentId: string
  personId: string
  teamName: string
  tournamentName: string
  sponsor: SponsorPublic | null | undefined
  games: PublicGame[]
}) {
  const [chosen, setChosen] = useState<string | null>(null)
  const gameId = chosen ?? games[games.length - 1]?.id
  const game = games.find((g) => g.id === gameId)
  const { data: box } = useQuery({
    queryKey: [...publicKey(orgSlug), tournamentId, "box", gameId],
    queryFn: async () =>
      (
        await PublicService.readPublicBoxScore({
          path: {
            org_slug: orgSlug,
            tournament_id: tournamentId,
            game_id: gameId as string,
          },
        })
      ).data,
    enabled: Boolean(gameId),
    retry: false,
  })
  const found = lineSide(box, personId)
  if (!game) return null
  return (
    <section
      aria-label="Placa de un partido"
      className="flex flex-col gap-3 rounded-xl border bg-card p-4 sm:flex-row sm:items-center"
    >
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <h2 className="font-semibold">Placa de un partido</h2>
        {games.length > 1 ? (
          <Select value={gameId} onValueChange={setChosen}>
            <SelectTrigger className="w-full sm:w-80" aria-label="Partido">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {games.map((g) => (
                <SelectItem key={g.id} value={g.id}>
                  {gameLabel(g, teamName)}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        ) : (
          <p className="text-sm text-muted-foreground">
            {gameLabel(game, teamName)}
          </p>
        )}
      </div>
      {found && (
        <PlayerLinePlacaButton
          tournamentName={tournamentName}
          game={game}
          side={found.side}
          line={found.line}
          sponsor={sponsor}
        />
      )}
    </section>
  )
}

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
    // Sin página del jugador (sin partidos u oculta, E13.4) da 404: no se reintenta.
    retry: false,
  })
  const { data: tournament } = useQuery(
    publicTournamentQueryOptions(orgSlug, tournamentId),
  )
  const favorites = useFavorites(orgSlug)
  // Los logros de la persona en todas sus organizaciones (E12.1); un menor no tiene.
  const achievements = useQuery({
    queryKey: ["public", "people", personId, "achievements"],
    queryFn: async () =>
      (
        await PublicService.readPublicAchievements({
          path: { person_id: personId },
        })
      ).data,
    retry: false,
  })
  if (isPending) return <Skeleton className="h-48 w-full" />
  if (isError || !data)
    return (
      <p className="text-muted-foreground">
        No hay una página de este jugador en el torneo.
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
      <div className="flex items-start gap-4">
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold tracking-tight">{data.name}</h1>
          <p className="text-muted-foreground">
            {data.team_name} · {data.games}{" "}
            {data.games === 1 ? "partido" : "partidos"}
          </p>
          {/* Su perfil de carrera por el link propio (E13.2); un menor no tiene. */}
          {data.link && (
            <Link
              to="/j/$link"
              params={{ link: data.link }}
              className="mt-1 inline-block text-sm font-medium text-primary hover:underline"
            >
              Ver su carrera →
            </Link>
          )}
        </div>
        {/* Favoritos (E13.5): a un menor no se lo sigue (a su equipo, sí). */}
        {!data.is_minor && (
          <FollowButton
            name={data.name}
            following={favorites.followsPlayer(personId)}
            onToggle={() =>
              favorites.togglePlayer({
                id: personId,
                name: data.name,
                tournamentId,
              })
            }
          />
        )}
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
      {!data.is_minor && (
        <AchievementCards
          achievements={achievements.data?.achievements ?? []}
          orgSlug={orgSlug}
        />
      )}
      {/* El resumen de temporada (E12.7), cuando terminó el torneo. */}
      {!data.is_minor && (
        <SeasonSummarySection
          orgSlug={orgSlug}
          tournamentId={tournamentId}
          personId={personId}
        />
      )}
      {/* Nunca para un menor: ni el botón ni la forma de armarla (E11.6). */}
      {!data.is_minor && tournament && data.game_ids.length > 0 && (
        <PlayerPlacaSection
          orgSlug={orgSlug}
          tournamentId={tournamentId}
          personId={personId}
          teamName={data.team_name}
          tournamentName={tournament.name}
          sponsor={tournament.sponsor}
          games={data.game_ids
            .map((id) => tournament.games.find((g) => g.id === id))
            .filter((g): g is PublicGame => Boolean(g))}
        />
      )}
      <ShotMap shots={shots.data ?? []} label={data.name} />
      <p className="text-sm text-muted-foreground">
        {data.efficiency_explained}. Promedio:{" "}
        {data.efficiency_average.toFixed(1)}.
      </p>
    </div>
  )
}
