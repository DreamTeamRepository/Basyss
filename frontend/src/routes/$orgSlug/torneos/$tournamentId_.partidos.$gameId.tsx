import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { type ReactNode, useEffect } from "react"
import { PublicService, type TeamBoxScorePublic } from "@/client"
import { STATUS_LABELS } from "@/components/Games/GameResultDialog"
import { PlayerLinePlacaButton, ResultPlacaButton } from "@/components/Placas"
import { GameAchievements } from "@/components/Public/Achievements"
import { PlayByPlay, useLivePlays } from "@/components/Public/LivePlays"
import { PlayerPageLink } from "@/components/Public/PlayerPageLink"
import PublicMvpPoll from "@/components/Public/PublicMvpPoll"
import {
  publicKey,
  publicTournamentQueryOptions,
} from "@/components/Public/queries"
import TeamCrest from "@/components/Public/TeamCrest"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { formatGameDate } from "@/lib/schedule"

export const Route = createFileRoute(
  "/$orgSlug/torneos/$tournamentId_/partidos/$gameId",
)({
  component: PublicGamePage,
})

const COLUMNS: Array<
  [string, (l: TeamBoxScorePublic["lines"][number]) => number]
> = [
  [
    "Pts",
    (l) => 2 * (l.two_made ?? 0) + 3 * (l.three_made ?? 0) + (l.free_made ?? 0),
  ],
  ["Reb", (l) => (l.offensive_rebounds ?? 0) + (l.defensive_rebounds ?? 0)],
  ["Asist", (l) => l.assists ?? 0],
  ["Rob", (l) => l.steals ?? 0],
  ["Tap", (l) => l.blocks ?? 0],
  ["Faltas", (l) => l.fouls ?? 0],
]

function TeamBox({
  team,
  orgSlug,
  tournamentId,
  placa,
}: {
  team: TeamBoxScorePublic
  orgSlug: string
  tournamentId: string
  /** El botón de la placa de cada línea (E11.6): null si no tiene (un menor). */
  placa?: (line: TeamBoxScorePublic["lines"][number]) => ReactNode
}) {
  return (
    <section
      aria-label={`Planilla de ${team.team_name}`}
      className="flex flex-col gap-2"
    >
      <h3 className="font-semibold">
        <Link
          to="/$orgSlug/torneos/$tournamentId/equipos/$registrationId"
          params={{
            orgSlug,
            tournamentId,
            registrationId: team.registration_id,
          }}
          className="hover:underline"
        >
          {team.team_name}
        </Link>{" "}
        · {team.points} puntos
      </h3>
      <div className="overflow-x-auto rounded-lg border bg-card">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Jugador</TableHead>
              {COLUMNS.map(([name]) => (
                <TableHead key={name} className="text-right">
                  {name}
                </TableHead>
              ))}
              {placa && (
                <TableHead className="w-10">
                  <span className="sr-only">Placa</span>
                </TableHead>
              )}
            </TableRow>
          </TableHeader>
          <TableBody>
            {team.lines.map((line) => (
              <TableRow key={line.roster_entry_id}>
                <TableCell className="font-medium whitespace-nowrap">
                  {line.jersey_number ?? "–"}{" "}
                  <PlayerPageLink
                    orgSlug={orgSlug}
                    tournamentId={tournamentId}
                    personId={line.person_id}
                    hidden={line.profile_hidden}
                  >
                    {line.first_name} {line.last_name}
                  </PlayerPageLink>
                </TableCell>
                {COLUMNS.map(([name, value]) => (
                  <TableCell key={name} className="text-right tabular">
                    {value(line)}
                  </TableCell>
                ))}
                {placa && (
                  <TableCell className="py-0 text-right">
                    {placa(line)}
                  </TableCell>
                )}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </section>
  )
}

/** La página pública del partido: resultado, parciales y, si el plan lo incluye, la
 * planilla de cada equipo. */
function PublicGamePage() {
  const { orgSlug, tournamentId, gameId } = Route.useParams()
  const path = {
    org_slug: orgSlug,
    tournament_id: tournamentId,
    game_id: gameId,
  }
  const { data: game, isPending } = useQuery({
    queryKey: [...publicKey(orgSlug), tournamentId, "game", gameId],
    queryFn: async () => (await PublicService.readPublicGame({ path })).data,
  })
  const { data: box, refetch: refetchBox } = useQuery({
    queryKey: [...publicKey(orgSlug), tournamentId, "box", gameId],
    queryFn: async () =>
      (await PublicService.readPublicBoxScore({ path })).data,
    retry: false,
  })
  // El nombre y el sponsor del torneo, para la placa (la misma consulta de la página
  // del torneo).
  const { data: tournament } = useQuery(
    publicTournamentQueryOptions(orgSlug, tournamentId),
  )
  const isLive = game?.status === "live"
  // Los logros que pasaron en el partido (E12.1): solo con el partido terminado.
  const isOver = game?.status === "final" || game?.status === "closed"
  const { data: achievements } = useQuery({
    queryKey: [...publicKey(orgSlug), tournamentId, "achievements", gameId],
    queryFn: async () =>
      (await PublicService.readPublicGameAchievements({ path })).data,
    enabled: isOver,
    retry: false,
  })
  const snapshot = useLivePlays(orgSlug, tournamentId, gameId, isLive)
  // La planilla parcial se rehace con cada jugada (E7.4): se relee cuando llega una.
  // biome-ignore lint/correctness/useExhaustiveDependencies: solo cuando cambia el cursor
  useEffect(() => {
    if (snapshot) refetchBox()
  }, [snapshot?.cursor])
  if (isPending) return <Skeleton className="h-48 w-full" />
  if (!game) return null
  const fromPlays = snapshot && snapshot.plays.length > 0
  const homeScore = fromPlays ? snapshot.home_score : game.home_score
  const awayScore = fromPlays ? snapshot.away_score : game.away_score
  const played = homeScore !== null && awayScore !== null
  // La placa del resultado, solo con el partido terminado (E11.5).
  const finished =
    (game.status === "final" || game.status === "closed") &&
    game.home_score !== null &&
    game.away_score !== null
  // La placa de la línea de cada jugador (E11.6): con el partido terminado y nunca de
  // un menor (lo decide el botón).
  const linePlaca =
    finished && tournament
      ? (side: "home" | "away") =>
          (line: TeamBoxScorePublic["lines"][number]) => (
            <PlayerLinePlacaButton
              compact
              tournamentName={tournament.name}
              game={game}
              side={side}
              line={line}
              sponsor={tournament.sponsor}
            />
          )
      : null
  const last = fromPlays ? snapshot.plays[snapshot.plays.length - 1] : null
  const names = new Map(
    [...(box?.home?.lines ?? []), ...(box?.away?.lines ?? [])].map((l) => [
      l.roster_entry_id,
      `${l.jersey_number ?? "–"} ${l.last_name}`,
    ]),
  )
  return (
    <div className="flex flex-col gap-6">
      <Link
        to="/$orgSlug/torneos/$tournamentId"
        params={{ orgSlug, tournamentId }}
        className="text-sm text-muted-foreground hover:underline"
      >
        ← Volver al torneo
      </Link>
      <section aria-label="Resultado" className="flex flex-col gap-1">
        <p className="text-sm text-muted-foreground">
          {game.stage_name} · {game.group_name} · {game.round_name}
        </p>
        <div className="flex items-center gap-3">
          <TeamCrest name={game.home} brand={game.home_brand} size="md" />
          <h1 className="text-2xl font-bold tracking-tight">
            {game.home}{" "}
            {played ? (
              <span className="tabular">
                {homeScore} a {awayScore}
              </span>
            ) : (
              "vs."
            )}{" "}
            {game.away}
          </h1>
          <TeamCrest name={game.away} brand={game.away_brand} size="md" />
        </div>
        <p className="text-sm text-muted-foreground">
          {isLive ? (
            <span className="font-semibold text-destructive">En vivo</span>
          ) : (
            STATUS_LABELS[game.status]
          )}
          {isLive &&
            last &&
            ` · ${last.period}.º cuarto · ${Math.floor(Math.ceil(last.clock_ms / 1000) / 60)}:${(Math.ceil(last.clock_ms / 1000) % 60).toString().padStart(2, "0")}`}
          {game.scheduled_at && ` · ${formatGameDate(game.scheduled_at)}`}
          {game.venue_name && ` · ${game.venue_name}`}
        </p>
        {game.referees.length > 0 && (
          <p className="text-sm text-muted-foreground">
            Árbitros: {game.referees.join(", ")}
          </p>
        )}
        {finished && tournament && (
          <div className="mt-2">
            <ResultPlacaButton
              tournamentName={tournament.name}
              game={game}
              box={box}
              sponsor={tournament.sponsor}
            />
          </div>
        )}
      </section>
      {isOver && (
        <GameAchievements
          achievements={achievements?.achievements ?? []}
          orgSlug={orgSlug}
          tournamentId={tournamentId}
        />
      )}
      {/* El MVP del público (E12.6): la votación, si el partido la tiene (con planilla
          y terminado; si no, la API da null). Sin estadísticas por jugador no hay. */}
      {finished && tournament?.player_stats && (
        <PublicMvpPoll
          orgSlug={orgSlug}
          tournamentId={tournamentId}
          game={game}
          tournamentName={tournament?.name}
          sponsor={tournament?.sponsor}
        />
      )}
      {game.periods && game.periods.length > 0 && (
        <section aria-label="Parciales" className="overflow-x-auto">
          <Table className="w-auto">
            <TableHeader>
              <TableRow>
                <TableHead>Equipo</TableHead>
                {game.periods.map((_, index) => (
                  <TableHead key={index} className="text-right">
                    {index < 4 ? `${index + 1}C` : `S${index - 3}`}
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {[game.home, game.away].map((team, side) => (
                <TableRow key={team}>
                  <TableCell className="font-medium">{team}</TableCell>
                  {game.periods?.map((period, index) => (
                    <TableCell key={index} className="text-right tabular">
                      {period[side]}
                    </TableCell>
                  ))}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </section>
      )}
      {box?.home && box.home.lines.length > 0 && (
        <TeamBox
          team={box.home}
          orgSlug={orgSlug}
          tournamentId={tournamentId}
          placa={linePlaca?.("home")}
        />
      )}
      {box?.away && box.away.lines.length > 0 && (
        <TeamBox
          team={box.away}
          orgSlug={orgSlug}
          tournamentId={tournamentId}
          placa={linePlaca?.("away")}
        />
      )}
      {fromPlays && (
        <PlayByPlay
          plays={snapshot.plays}
          home={game.home}
          away={game.away}
          name={(id) => names.get(id) ?? "Jugador"}
        />
      )}
    </div>
  )
}
