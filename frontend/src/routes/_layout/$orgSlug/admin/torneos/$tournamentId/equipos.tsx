import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { useMemo } from "react"

import { PendingRows } from "@/components/People/PageStates"
import { myTeamsQueryOptions } from "@/components/Teams/queries"
import RegistrationsTab from "@/components/Teams/RegistrationsTab"
import { tournamentQueryOptions } from "@/components/Tournaments/queries"
import useAuth from "@/hooks/useAuth"
import { organizationQueryOptions } from "@/hooks/useOrganizations"
import { canManageOrganization } from "@/lib/roles"

const NONE = new Set<string>()

export const Route = createFileRoute(
  "/_layout/$orgSlug/admin/torneos/$tournamentId/equipos",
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
  const canManage = canManageOrganization(organization.roles, user)
  const isDelegate = organization.roles.includes("delegate")
  // Cada inscripción lleva a su plantel; el delegado entra solo a los de sus equipos.
  const myTeams = useQuery({
    ...myTeamsQueryOptions(orgSlug),
    enabled: isDelegate,
  })
  const myTeamIds = useMemo(
    () => new Set((myTeams.data?.data ?? []).map((team) => team.id)),
    [myTeams.data],
  )
  if (!tournament || (isDelegate && myTeams.isPending)) return <PendingRows />

  return (
    <RegistrationsTab
      orgSlug={orgSlug}
      tournamentId={tournamentId}
      tournamentName={tournament.name}
      canManage={canManage}
      rosterTeamIds={canManage || !isDelegate ? null : myTeamIds}
      myTeamIds={isDelegate ? myTeamIds : NONE}
    />
  )
}
