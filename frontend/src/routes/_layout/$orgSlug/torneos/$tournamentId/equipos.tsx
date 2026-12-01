import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"

import { PendingRows } from "@/components/People/PageStates"
import RegistrationsTab from "@/components/Teams/RegistrationsTab"
import { tournamentQueryOptions } from "@/components/Tournaments/queries"
import useAuth from "@/hooks/useAuth"
import { organizationQueryOptions } from "@/hooks/useOrganizations"
import { canManageOrganization } from "@/lib/roles"

// TODO(E3.5): sumar el plantel de cada equipo inscripto.
export const Route = createFileRoute(
  "/_layout/$orgSlug/torneos/$tournamentId/equipos",
)({
  component: Registrations,
  head: () => ({
    meta: [
      {
        title: "Equipos · Torneo · BasquetApp",
      },
    ],
  }),
})

function Registrations() {
  const { orgSlug, tournamentId } = Route.useParams()
  const { user } = useAuth()
  const { data: organization } = useSuspenseQuery(
    organizationQueryOptions(orgSlug),
  )
  // La ficha ya cargó el torneo.
  const { data: tournament } = useQuery(
    tournamentQueryOptions(orgSlug, tournamentId),
  )
  if (!tournament) return <PendingRows />

  return (
    <RegistrationsTab
      orgSlug={orgSlug}
      tournamentId={tournamentId}
      tournamentName={tournament.name}
      canManage={canManageOrganization(organization.roles, user)}
    />
  )
}
