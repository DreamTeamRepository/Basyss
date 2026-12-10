import { useQueries, useQuery } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"
import { X } from "lucide-react"

import {
  type PublicGame,
  type PublicOrganization,
  PublicService,
  type PublicTournamentDetail,
} from "@/client"
import { lineSide } from "@/components/Placas/PlayerLinePlaca"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import {
  type FavoritePlayer,
  type FavoriteTeam,
  useFavorites,
} from "@/hooks/useFavorites"
import { formatGameDate } from "@/lib/schedule"
import { cn } from "@/lib/utils"
import { publicPlayerLink } from "./links"
import { publicKey, publicTournamentQueryOptions } from "./queries"
import TeamCrest from "./TeamCrest"

/** "Lo que seguís" (E13.5), arriba del inicio público de la organización: el partido en
 * vivo o el próximo de cada equipo seguido y el último partido de cada jugador seguido.
 * Lo seguido está en el dispositivo; acá solo se leen las páginas públicas de siempre
 * (las mismas consultas, compartidas con las páginas del torneo y del jugador). */
export function FollowingSection({
  orgSlug,
  organization,
}: {
  orgSlug: string
  organization: PublicOrganization
}) {
  const favorites = useFavorites(orgSlug)
  if (!favorites.hasAny) return null
  return (
    <section
      aria-label="Lo que seguís"
      className="flex flex-col gap-3 rounded-xl border bg-card p-4"
    >
      <h2 className="font-semibold">Lo que seguís</h2>
      {favorites.teams.length > 0 && (
        <FollowedTeams
          orgSlug={orgSlug}
          organization={organization}
          teams={favorites.teams}
          onUnfollow={favorites.toggleTeam}
        />
      )}
      {favorites.players.length > 0 && (
        <ul
          aria-label="Jugadores que seguís"
          className={cn(
            "flex flex-col divide-y",
            favorites.teams.length > 0 && "border-t",
          )}
        >
          {favorites.players.map((player) => (
            <FollowedPlayer
              key={player.id}
              orgSlug={orgSlug}
              organization={organization}
              player={player}
              onUnfollow={() => favorites.togglePlayer(player)}
            />
          ))}
        </ul>
      )}
    </section>
  )
}

/** Los torneos donde buscar los partidos de los equipos: los de la temporada más nueva,
 * los que tienen un partido en vivo y los que se siguieron. */
const candidateTournaments = (
  organization: PublicOrganization,
  teams: FavoriteTeam[],
) => {
  const seasonOf = (t: PublicOrganization["tournaments"][number]) =>
    t.season_id ?? t.season_name
  const latest = [...organization.tournaments].sort((a, b) =>
    (b.season_starts_on ?? "").localeCompare(a.season_starts_on ?? ""),
  )[0]
  const known = new Set(organization.tournaments.map((t) => t.id))
  return [
    ...new Set([
      ...organization.tournaments
        .filter((t) => latest && seasonOf(t) === seasonOf(latest))
        .map((t) => t.id),
      ...(organization.live_games ?? []).map((g) => g.tournament_id),
      ...teams.map((t) => t.tournamentId).filter((id) => known.has(id)),
    ]),
  ]
}

interface TeamGame {
  game: PublicGame
  tournament: PublicTournamentDetail
}

// Un partido programado que empezó hace menos que esto todavía es "el próximo" (quizás
// se está por empezar); si es más viejo y sigue programado, le falta el resultado.
const PENDING_AFTER_MS = 3 * 60 * 60 * 1000

/** El partido que importa de un equipo: el que se está jugando; si no, el próximo
 * programado (los sin día y hora, después); y si no, el que quedó sin resultado. */
const teamGame = (
  teamId: string,
  tournaments: PublicTournamentDetail[],
  now: number,
): TeamGame | null => {
  const games = tournaments.flatMap((tournament) =>
    tournament.games
      .filter((g) => g.home_team_id === teamId || g.away_team_id === teamId)
      .map((game) => ({ game, tournament })),
  )
  const live = games.find(({ game }) => game.status === "live")
  if (live) return live
  const scheduled = games.filter(({ game }) => game.status === "scheduled")
  const time = ({ game }: TeamGame) =>
    game.scheduled_at ? Date.parse(game.scheduled_at) : null
  const upcoming = scheduled
    .filter((g) => {
      const at = time(g)
      return at === null || at >= now - PENDING_AFTER_MS
    })
    .sort((a, b) => (time(a) ?? Infinity) - (time(b) ?? Infinity))
  if (upcoming.length) return upcoming[0]
  return scheduled.sort((a, b) => (time(b) ?? 0) - (time(a) ?? 0))[0] ?? null
}

function FollowedTeams({
  orgSlug,
  organization,
  teams,
  onUnfollow,
}: {
  orgSlug: string
  organization: PublicOrganization
  teams: FavoriteTeam[]
  onUnfollow: (team: FavoriteTeam) => void
}) {
  const results = useQueries({
    queries: candidateTournaments(organization, teams).map((id) =>
      publicTournamentQueryOptions(orgSlug, id),
    ),
  })
  const loading = results.some((r) => r.isPending)
  const tournaments = results.flatMap((r) => (r.data ? [r.data] : []))
  return (
    <ul aria-label="Equipos que seguís" className="flex flex-col divide-y">
      {teams.map((team) => (
        <li key={team.id} className="flex items-center gap-2 py-2">
          {loading ? (
            <Skeleton className="h-10 flex-1" />
          ) : (
            <FollowedTeamGame
              orgSlug={orgSlug}
              organization={organization}
              team={team}
              found={teamGame(team.id, tournaments, Date.now())}
            />
          )}
          <UnfollowButton name={team.name} onClick={() => onUnfollow(team)} />
        </li>
      ))}
    </ul>
  )
}

function FollowedTeamGame({
  orgSlug,
  organization,
  team,
  found,
}: {
  orgSlug: string
  organization: PublicOrganization
  team: FavoriteTeam
  found: TeamGame | null
}) {
  if (!found)
    return (
      <Link
        to="/$orgSlug/torneos/$tournamentId/equipos/$registrationId"
        params={{
          orgSlug,
          tournamentId: team.tournamentId,
          registrationId: team.registrationId,
        }}
        className="flex min-w-0 flex-1 flex-col rounded-md px-2 py-1 hover:bg-accent"
      >
        <span className="truncate font-medium">{team.name}</span>
        <span className="text-sm text-muted-foreground">
          Sin partidos programados
        </span>
      </Link>
    )
  const { game, tournament } = found
  const home = game.home_team_id === team.id
  const isLive = game.status === "live"
  const pending =
    !isLive &&
    game.scheduled_at !== null &&
    Date.parse(game.scheduled_at) < Date.now() - PENDING_AFTER_MS
  // En vivo, el resultado del inicio (en los jugada a jugada sale de las jugadas).
  const live = organization.live_games?.find((g) => g.id === game.id)
  const homeScore = live?.home_score ?? game.home_score ?? 0
  const awayScore = live?.away_score ?? game.away_score ?? 0
  return (
    <Link
      to="/$orgSlug/torneos/$tournamentId/partidos/$gameId"
      params={{ orgSlug, tournamentId: tournament.id, gameId: game.id }}
      aria-label={`${team.name}: ${isLive ? "en vivo" : pending ? "partido sin resultado" : "próximo partido"}, ${game.home} vs. ${game.away}`}
      className="flex min-w-0 flex-1 items-center gap-3 rounded-md px-2 py-1 hover:bg-accent"
    >
      <TeamCrest
        name={team.name}
        shortName={home ? game.home_short_name : game.away_short_name}
        brand={home ? game.home_brand : game.away_brand}
      />
      <span className="flex min-w-0 flex-1 flex-col">
        <span className="font-medium break-words">{team.name}</span>
        <span className="truncate text-sm text-muted-foreground">
          vs. {home ? game.away : game.home} · {tournament.name}
        </span>
      </span>
      {isLive ? (
        <span className="flex shrink-0 flex-col items-end gap-1">
          <Badge variant="live" className="gap-1.5">
            <span className="size-1.5 animate-pulse rounded-full bg-current motion-reduce:animate-none" />
            EN VIVO
          </Badge>
          <span className="font-semibold text-live tabular">
            {homeScore} a {awayScore}
          </span>
        </span>
      ) : (
        <span className="shrink-0 text-right text-sm">
          <span className="block text-xs text-muted-foreground">
            {pending ? "Sin resultado" : "Próximo"}
          </span>
          <span className="tabular">
            {formatGameDate(game.scheduled_at) ?? "Sin día"}
          </span>
        </span>
      )}
    </Link>
  )
}

/** El torneo más nuevo de la persona en esta organización, según su carrera; si la
 * carrera no lo dice (por ejemplo, una persona que también juega en una organización
 * real y esta es una demo), el torneo donde se la siguió. */
const latestTournament = (
  organization: PublicOrganization,
  orgSlug: string,
  career: {
    tournaments: { organization_slug: string; tournament_id: string }[]
  },
  fallback: string,
) => {
  const ids = new Set(
    career.tournaments
      .filter((t) => t.organization_slug === orgSlug)
      .map((t) => t.tournament_id),
  )
  const latest = organization.tournaments
    .filter((t) => ids.has(t.id))
    .sort((a, b) =>
      (b.season_starts_on ?? "").localeCompare(a.season_starts_on ?? ""),
    )[0]
  return latest?.id ?? fallback
}

function FollowedPlayer({
  orgSlug,
  organization,
  player,
  onUnfollow,
}: {
  orgSlug: string
  organization: PublicOrganization
  player: FavoritePlayer
  onUnfollow: () => void
}) {
  const career = useQuery({
    queryKey: ["public", "people", player.id, "career"],
    queryFn: async () =>
      (await PublicService.readPublicCareer({ path: { person_id: player.id } }))
        .data,
    retry: false,
  })
  const tournamentId = career.data
    ? latestTournament(organization, orgSlug, career.data, player.tournamentId)
    : player.tournamentId
  const path = {
    org_slug: orgSlug,
    tournament_id: tournamentId,
    person_id: player.id,
  }
  // La misma consulta de la página del jugador.
  const stats = useQuery({
    queryKey: [...publicKey(orgSlug), tournamentId, "player", player.id],
    queryFn: async () => (await PublicService.readPublicPlayer({ path })).data,
    enabled: !career.isPending,
    retry: false,
  })
  const ids = stats.data?.game_ids ?? []
  const gameId = ids[ids.length - 1]
  const { data: tournament } = useQuery({
    ...publicTournamentQueryOptions(orgSlug, tournamentId),
    enabled: Boolean(gameId),
  })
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
  const game = tournament?.games.find((g) => g.id === gameId)
  const found = lineSide(box, player.id)
  const line = found?.line
  const name = stats.data?.name ?? player.name
  const teamName = stats.data?.team_name
  const loading = career.isPending || stats.isPending
  // Sin su página en el torneo (por ejemplo, ocultó su perfil de carrera, E13.4): el
  // nombre que se guardó al seguirlo, sin link, y se lo puede dejar de seguir.
  const unavailable = !loading && stats.isError
  return (
    <li className="flex items-center gap-2 py-2">
      {loading ? (
        <Skeleton className="h-10 flex-1" />
      ) : unavailable ? (
        <div className="flex min-w-0 flex-1 flex-col gap-0.5 px-2 py-1">
          <span className="truncate font-medium">{name}</span>
          <span className="text-sm text-muted-foreground">
            Su perfil no está disponible
          </span>
        </div>
      ) : (
        <div className="flex min-w-0 flex-1 flex-col gap-0.5 px-2 py-1">
          <Link
            {...publicPlayerLink(
              orgSlug,
              tournamentId,
              player.id,
              career.data?.link ?? stats.data?.link,
            )}
            className="truncate font-medium hover:underline"
          >
            {name}
          </Link>
          {game ? (
            <Link
              to="/$orgSlug/torneos/$tournamentId/partidos/$gameId"
              params={{ orgSlug, tournamentId, gameId: game.id }}
              className="flex flex-col text-sm text-muted-foreground hover:underline"
            >
              <span className="truncate">
                <span className="text-foreground">Último partido:</span>{" "}
                {lastGameLabel(
                  game,
                  found ? found.side === "home" : game.home === teamName,
                )}
              </span>
              {line && (
                <span className="tabular">
                  {line.points} pts · {line.rebounds} reb · {line.assists ?? 0}{" "}
                  asist
                </span>
              )}
            </Link>
          ) : (
            <span className="text-sm text-muted-foreground">
              {teamName ? `${teamName} · ` : ""}
              {gameId
                ? "Cargando el último partido…"
                : "Sin partidos terminados"}
            </span>
          )}
        </div>
      )}
      <UnfollowButton name={name} onClick={onUnfollow} />
    </li>
  )
}

/** "vs. Visita · 74-68", visto desde el equipo del jugador. */
const lastGameLabel = (game: PublicGame, home: boolean) => {
  const rival = home ? game.away : game.home
  const own = home ? game.home_score : game.away_score
  const other = home ? game.away_score : game.home_score
  return `vs. ${rival} · ${own ?? 0}-${other ?? 0}`
}

function UnfollowButton({
  name,
  onClick,
}: {
  name: string
  onClick: () => void
}) {
  return (
    <Button
      type="button"
      variant="ghost"
      size="icon-sm"
      aria-label={`Dejar de seguir a ${name}`}
      title={`Dejar de seguir a ${name}`}
      onClick={onClick}
      className="shrink-0 text-muted-foreground"
    >
      <X aria-hidden="true" />
    </Button>
  )
}
