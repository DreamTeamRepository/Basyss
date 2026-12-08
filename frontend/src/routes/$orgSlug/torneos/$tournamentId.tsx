import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"

import { PublicService, type SponsorPublic } from "@/client"
import { RoundPreviewPlacaButton } from "@/components/Placas"
import {
  LeadersPlacaButton,
  statsWithLeaders,
} from "@/components/Placas/LeadersPlaca"
import { TablePlacaButton } from "@/components/Placas/TablePlaca"
import PublicGameRow from "@/components/Public/PublicGameRow"
import {
  publicKey,
  publicTournamentQueryOptions,
  STAT_LABELS,
} from "@/components/Public/queries"
import {
  RoundAwardsPanel,
  roundAwardsQueryOptions,
} from "@/components/Public/RoundAwards"
import { SponsorCredit } from "@/components/Public/SponsorCredit"
import { StandingsView } from "@/components/Standings/StandingsTable"
import { Skeleton } from "@/components/ui/skeleton"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"

export const Route = createFileRoute("/$orgSlug/torneos/$tournamentId")({
  component: PublicTournament,
})

function PublicStandings({
  orgSlug,
  tournamentId,
  groupId,
  groupName,
  stageName,
  tournamentName,
  sponsor,
}: {
  orgSlug: string
  tournamentId: string
  groupId: string
  groupName: string
  stageName: string
  tournamentName: string
  sponsor: SponsorPublic | null | undefined
}) {
  const { data } = useQuery({
    queryKey: [...publicKey(orgSlug), tournamentId, "standings", groupId],
    queryFn: async () =>
      (
        await PublicService.readPublicStandings({
          path: {
            org_slug: orgSlug,
            tournament_id: tournamentId,
            group_id: groupId,
          },
        })
      ).data,
  })
  if (!data) return <Skeleton className="h-40 w-full" />
  return (
    <div className="flex flex-col gap-2">
      <StandingsView data={data} groupName={groupName} />
      {/* Con al menos un partido jugado: una tabla en cero no se comparte. */}
      {data.rows.some((row) => row.played > 0) && (
        <div>
          <TablePlacaButton
            tournamentName={tournamentName}
            stageName={stageName}
            groupName={groupName}
            standings={data}
            sponsor={sponsor}
          />
        </div>
      )}
    </div>
  )
}

function PublicLeaders({
  orgSlug,
  tournamentId,
  tournamentName,
  context,
  sponsor,
}: {
  orgSlug: string
  tournamentId: string
  tournamentName: string
  context: string
  sponsor: SponsorPublic | null | undefined
}) {
  const { data } = useQuery({
    queryKey: [...publicKey(orgSlug), tournamentId, "leaders"],
    queryFn: async () =>
      (
        await PublicService.readPublicLeaders({
          path: { org_slug: orgSlug, tournament_id: tournamentId },
        })
      ).data,
  })
  if (!data) return <Skeleton className="h-40 w-full" />
  // La placa de líderes (E11.8): con todas las estadísticas o con una sola.
  const withLeaders = new Set(statsWithLeaders(data).map((s) => s.stat))
  const placa = { tournamentName, context, leaders: data, sponsor }
  return (
    <div className="flex flex-col gap-4">
      {withLeaders.size > 0 && (
        <div className="flex flex-wrap items-center justify-end gap-x-3 gap-y-2">
          <p className="text-sm text-muted-foreground">
            El líder de cada estadística en una placa
          </p>
          <LeadersPlacaButton variant={{ kind: "all" }} {...placa} />
        </div>
      )}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {data.stats.map((stat) => {
          const title = STAT_LABELS[stat.stat] ?? stat.stat
          return (
            <section
              key={stat.stat}
              aria-label={`Líderes en ${title}`}
              className="rounded-lg border bg-card p-4"
            >
              <div className="mb-2 flex items-center justify-between gap-2">
                <h3 className="font-semibold">{title}</h3>
                {withLeaders.has(stat.stat) && (
                  <LeadersPlacaButton
                    variant={{ kind: "stat", stat: stat.stat }}
                    className="h-8 px-2 text-xs"
                    {...placa}
                  />
                )}
              </div>
              {stat.leaders.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  Sin datos todavía.
                </p>
              ) : (
                <ol className="flex flex-col gap-1 text-sm">
                  {stat.leaders.slice(0, 5).map((leader) => (
                    <li
                      key={leader.person_id}
                      className="flex justify-between gap-2"
                    >
                      <span className="min-w-0 truncate">
                        {leader.position}.{" "}
                        <Link
                          to="/$orgSlug/torneos/$tournamentId/jugadores/$personId"
                          params={{
                            orgSlug,
                            tournamentId,
                            personId: leader.person_id,
                          }}
                          className="hover:underline"
                        >
                          {leader.name}
                        </Link>{" "}
                        <span className="text-muted-foreground">
                          {leader.team_name}
                        </span>
                      </span>
                      <span className="tabular">
                        {leader.average.toFixed(1)}
                      </span>
                    </li>
                  ))}
                </ol>
              )}
            </section>
          )
        })}
      </div>
    </div>
  )
}

/** El torneo público: fixture con resultados, tablas y líderes. */
function PublicTournament() {
  const { orgSlug, tournamentId } = Route.useParams()
  const { data, isPending } = useQuery(
    publicTournamentQueryOptions(orgSlug, tournamentId),
  )
  // El MVP y el equipo ideal de cada fecha completa (E12.3).
  const { data: awards } = useQuery({
    ...roundAwardsQueryOptions(orgSlug, tournamentId),
    enabled: data?.player_stats === true,
  })
  if (isPending) return <Skeleton className="h-64 w-full" />
  if (!data) return null
  const tables = data.groups.filter((g) => g.format === "round_robin")
  return (
    <div className="flex flex-col gap-4">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">{data.name}</h1>
        <p className="text-muted-foreground">
          {data.category_name} · {data.season_name}
        </p>
        {data.sponsor && (
          <SponsorCredit sponsor={data.sponsor} className="mt-2" />
        )}
      </div>
      <Tabs defaultValue="partidos">
        <TabsList>
          <TabsTrigger value="partidos">Partidos</TabsTrigger>
          <TabsTrigger value="tablas">Posiciones</TabsTrigger>
          {data.player_stats && (
            <TabsTrigger value="lideres">Líderes</TabsTrigger>
          )}
        </TabsList>
        <TabsContent value="partidos" className="flex flex-col gap-6 pt-2">
          {data.groups.map((group) => {
            const games = data.games.filter((g) => g.group_id === group.id)
            const rounds = [...new Set(games.map((g) => g.round_name))]
            return (
              <section
                key={group.id}
                aria-label={`Partidos de ${group.name}`}
                className="flex flex-col gap-3"
              >
                <h2 className="text-lg font-semibold">
                  {group.stage_name === group.name
                    ? group.name
                    : `${group.stage_name} · ${group.name}`}
                </h2>
                {rounds.map((round) => {
                  const roundGames = games.filter((g) => g.round_name === round)
                  // La previa (E11.9): los partidos que todavía no se jugaron.
                  const upcoming = roundGames.filter(
                    (g) => g.status === "scheduled",
                  )
                  const byes = (data.byes ?? [])
                    .filter(
                      (b) => b.group_id === group.id && b.round_name === round,
                    )
                    .map((b) => b.label)
                  const roundAwards = awards?.rounds.find(
                    (r) => r.group_id === group.id && r.round_name === round,
                  )
                  return (
                    <div key={round} className="rounded-lg border bg-card">
                      <div className="flex min-h-11 items-center justify-between gap-2 border-b px-3 py-1">
                        <h3 className="text-sm font-medium text-muted-foreground">
                          {round}
                        </h3>
                        {upcoming.length > 0 && (
                          <RoundPreviewPlacaButton
                            tournamentName={data.name}
                            roundName={round}
                            games={upcoming}
                            byes={byes}
                            sponsor={data.sponsor}
                          />
                        )}
                      </div>
                      <ul aria-label={`${group.name}, ${round}`}>
                        {roundGames.map((game) => (
                          <PublicGameRow
                            key={game.id}
                            game={game}
                            orgSlug={orgSlug}
                            tournamentId={tournamentId}
                          />
                        ))}
                      </ul>
                      {byes.length > 0 && (
                        <p className="border-t px-3 py-2 text-sm">
                          <span className="text-muted-foreground">Libre:</span>{" "}
                          {byes.join(", ")}
                        </p>
                      )}
                      {roundAwards && (
                        <RoundAwardsPanel
                          awards={roundAwards}
                          orgSlug={orgSlug}
                          tournamentId={tournamentId}
                          placa={{
                            tournamentName: data.name,
                            sponsor: data.sponsor,
                          }}
                          className="border-t"
                        />
                      )}
                    </div>
                  )
                })}
              </section>
            )
          })}
        </TabsContent>
        <TabsContent value="tablas" className="flex flex-col gap-6 pt-2">
          {tables.length === 0 ? (
            <p className="text-muted-foreground">
              Este torneo no tiene tablas.
            </p>
          ) : (
            tables.map((group) => (
              <PublicStandings
                key={group.id}
                orgSlug={orgSlug}
                tournamentId={tournamentId}
                groupId={group.id}
                groupName={group.name}
                stageName={group.stage_name}
                tournamentName={data.name}
                sponsor={data.sponsor}
              />
            ))
          )}
        </TabsContent>
        {data.player_stats && (
          <TabsContent value="lideres" className="pt-2">
            <PublicLeaders
              orgSlug={orgSlug}
              tournamentId={tournamentId}
              tournamentName={data.name}
              context={`${data.category_name} · ${data.season_name}`}
              sponsor={data.sponsor}
            />
          </TabsContent>
        )}
      </Tabs>
    </div>
  )
}
