import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import {
  createFileRoute,
  Outlet,
  Link as RouterLink,
} from "@tanstack/react-router"
import { ArrowLeft } from "lucide-react"

import ErrorComponent from "@/components/Common/ErrorComponent"
import { PendingRows } from "@/components/People/PageStates"
import DeleteTournament from "@/components/Tournaments/DeleteTournament"
import { tournamentQueryOptions } from "@/components/Tournaments/queries"
import TournamentDialog from "@/components/Tournaments/TournamentDialog"
import TournamentTabs from "@/components/Tournaments/TournamentTabs"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import useAuth from "@/hooks/useAuth"
import { isNotFound, organizationQueryOptions } from "@/hooks/useOrganizations"
import { canManageOrganization } from "@/lib/roles"
import { rulesetSummary } from "@/lib/ruleset"

/** La ficha del torneo: encabezado y pestañas. Cada pestaña es una ruta hija. */
export const Route = createFileRoute(
  "/_layout/$orgSlug/admin/torneos/$tournamentId",
)({
  component: TournamentLayout,
  head: () => ({
    meta: [
      {
        title: "Torneo · BasquetApp",
      },
    ],
  }),
})

function BackLink({ orgSlug }: { orgSlug: string }) {
  return (
    <Button variant="ghost" size="sm" className="-ml-3 w-fit" asChild>
      <RouterLink to="/$orgSlug/admin/torneos" params={{ orgSlug }}>
        <ArrowLeft aria-hidden />
        Torneos
      </RouterLink>
    </Button>
  )
}

function TournamentLayout() {
  const { orgSlug, tournamentId } = Route.useParams()
  const { user } = useAuth()
  // El layout de la organización ya la cargó.
  const { data: organization } = useSuspenseQuery(
    organizationQueryOptions(orgSlug),
  )
  const { data: tournament, error } = useQuery(
    tournamentQueryOptions(orgSlug, tournamentId),
  )

  if (error) {
    if (!isNotFound(error)) return <ErrorComponent />
    return (
      <div className="flex flex-col gap-4">
        <BackLink orgSlug={orgSlug} />
        <h1 className="text-2xl font-bold">
          Ese torneo no está en la organización
        </h1>
        <p className="text-muted-foreground">
          Puede que lo hayan borrado. Buscalo en la lista de torneos.
        </p>
      </div>
    )
  }

  if (!tournament) return <PendingRows rows={6} />

  const canManage = canManageOrganization(organization.roles, user)

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-3">
        <BackLink orgSlug={orgSlug} />
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex min-w-0 flex-col gap-1.5">
            <h1 className="text-2xl font-bold tracking-tight break-words">
              {tournament.name}
            </h1>
            <p className="text-muted-foreground">
              {tournament.category.name} · Temporada{" "}
              <span className="tabular">{tournament.season.name}</span>
            </p>
            <Badge variant="secondary">
              {rulesetSummary(tournament.differs_from_fiba.length)}
            </Badge>
          </div>
          {canManage && (
            <div className="flex gap-2">
              <TournamentDialog orgSlug={orgSlug} tournament={tournament} />
              <DeleteTournament orgSlug={orgSlug} tournament={tournament} />
            </div>
          )}
        </div>
      </div>

      <TournamentTabs
        orgSlug={orgSlug}
        tournamentId={tournamentId}
        canManage={canManage}
      />
      <Outlet />
    </div>
  )
}
