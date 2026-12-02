import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { useMemo } from "react"

import RosterView from "@/components/Rosters/RosterView"
import useAuth from "@/hooks/useAuth"
import { organizationQueryOptions } from "@/hooks/useOrganizations"
import { canReadPeople } from "@/lib/people"
import { canManageOrganization } from "@/lib/roles"

/** El plantel de un equipo inscripto, dentro de la pestaña Equipos del torneo. */
export const Route = createFileRoute(
  "/_layout/$orgSlug/admin/torneos/$tournamentId/equipos_/$registrationId",
)({
  component: Roster,
  head: () => ({
    meta: [
      {
        title: "Plantel · Torneo · BasquetApp",
      },
    ],
  }),
})

function Roster() {
  const { orgSlug, tournamentId, registrationId } = Route.useParams()
  const { user } = useAuth()
  // El layout de la organización ya la cargó.
  const { data: organization } = useSuspenseQuery(
    organizationQueryOptions(orgSlug),
  )
  const roster = useMemo(
    () => ({ orgSlug, tournamentId, registrationId }),
    [orgSlug, tournamentId, registrationId],
  )

  return (
    <RosterView
      roster={roster}
      isAdmin={canManageOrganization(organization.roles, user)}
      canOpenPeople={canReadPeople(organization.roles, user)}
    />
  )
}
