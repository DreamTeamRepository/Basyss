import { useQueries, useQuery } from "@tanstack/react-query"
import { Link as RouterLink } from "@tanstack/react-router"
import { ChevronRight } from "lucide-react"

import type { TeamPublic, TeamRostersPublic } from "@/client"
import TeamCrest from "@/components/Public/TeamCrest"
import { Skeleton } from "@/components/ui/skeleton"
import { myTeamsQueryOptions } from "../Teams/queries"
import TeamBrandDialog from "../Teams/TeamBrandDialog"
import { playersLabel, teamRostersQueryOptions } from "./queries"

const TeamRosters = ({
  orgSlug,
  team,
  rosters,
}: {
  orgSlug: string
  team: TeamPublic
  rosters: TeamRostersPublic | undefined
}) => {
  const list = rosters?.data
  return (
    <li className="flex flex-col">
      <div className="flex items-center gap-2 px-3 pt-3 pb-1">
        <TeamCrest
          name={team.name}
          shortName={team.short_name}
          brand={team.brand}
          size="sm"
        />
        <h3 className="font-semibold">{team.name}</h3>
        <span className="text-xs font-semibold text-muted-foreground tabular">
          {team.short_name}
        </span>
        <span className="ml-auto">
          <TeamBrandDialog orgSlug={orgSlug} team={team} />
        </span>
      </div>
      {list === undefined ? (
        <div className="px-3 pb-3" aria-busy="true">
          <Skeleton className="h-11 w-full" />
        </div>
      ) : list.length === 0 ? (
        <p className="px-3 pb-3 text-sm text-muted-foreground">
          Todavía no está inscripto en ningún torneo.
        </p>
      ) : (
        <ul className="pb-1">
          {list.map((roster) => (
            <li key={roster.registration_id}>
              <RouterLink
                to="/$orgSlug/admin/torneos/$tournamentId/equipos/$registrationId"
                params={{
                  orgSlug,
                  tournamentId: roster.tournament_id,
                  registrationId: roster.registration_id,
                }}
                aria-label={`Plantel de ${team.name} en ${roster.tournament_name}`}
                className="flex min-h-11 items-center gap-3 px-3 py-2 hover:bg-accent/50 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
              >
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-medium">
                    {roster.tournament_name}
                  </span>
                  <span className="block truncate text-xs text-muted-foreground">
                    {roster.category_name} · Temporada{" "}
                    <span className="tabular">{roster.season_name}</span>
                  </span>
                </span>
                <span className="shrink-0 text-sm text-muted-foreground tabular">
                  {playersLabel(roster.active_count)}
                </span>
                <ChevronRight
                  className="size-4 shrink-0 text-muted-foreground"
                  aria-hidden
                />
              </RouterLink>
            </li>
          ))}
        </ul>
      )}
    </li>
  )
}

/** Para el delegado: acceso directo a los planteles de sus equipos. */
const MyRosters = ({ orgSlug }: { orgSlug: string }) => {
  const { data: teams } = useQuery(myTeamsQueryOptions(orgSlug))
  const teamList = teams?.data ?? []
  const rosters = useQueries({
    queries: teamList.map((team) => teamRostersQueryOptions(orgSlug, team.id)),
  })

  if (!teams) return null

  return (
    <section aria-labelledby="my-rosters-title" className="flex flex-col gap-3">
      <div>
        <h2 id="my-rosters-title" className="text-base font-semibold">
          Tus equipos
        </h2>
        <p className="text-sm text-muted-foreground">
          Los planteles que cargás como delegado, uno por torneo, y el escudo de
          cada equipo.
        </p>
      </div>
      {teamList.length === 0 ? (
        <p className="rounded-lg border border-dashed px-4 py-8 text-center text-sm text-muted-foreground">
          Todavía no sos delegado de ningún equipo. Pedíselo al administrador de
          la organización.
        </p>
      ) : (
        <ul className="divide-y rounded-lg border bg-card">
          {teamList.map((team, index) => (
            <TeamRosters
              key={team.id}
              orgSlug={orgSlug}
              team={team}
              rosters={rosters[index]?.data}
            />
          ))}
        </ul>
      )}
    </section>
  )
}

export default MyRosters
