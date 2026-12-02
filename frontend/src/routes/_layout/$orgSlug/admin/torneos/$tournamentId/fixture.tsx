import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"

import FixtureTab from "@/components/Fixtures/FixtureTab"
import useAuth from "@/hooks/useAuth"
import { organizationQueryOptions } from "@/hooks/useOrganizations"
import { canManageOrganization } from "@/lib/roles"

export const Route = createFileRoute(
  "/_layout/$orgSlug/admin/torneos/$tournamentId/fixture",
)({
  component: Fixture,
  head: () => ({
    meta: [
      {
        title: "Fixture · Torneo · BasquetApp",
      },
    ],
  }),
})

function Fixture() {
  const { orgSlug, tournamentId } = Route.useParams()
  const { user } = useAuth()
  const { data: organization } = useSuspenseQuery(
    organizationQueryOptions(orgSlug),
  )
  return (
    <FixtureTab
      orgSlug={orgSlug}
      tournamentId={tournamentId}
      canManage={canManageOrganization(organization.roles, user)}
    />
  )
}
