import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"

import RulesetTab from "@/components/Tournaments/RulesetTab"
import useAuth from "@/hooks/useAuth"
import { organizationQueryOptions } from "@/hooks/useOrganizations"
import { canManageOrganization } from "@/lib/roles"

export const Route = createFileRoute(
  "/_layout/$orgSlug/admin/torneos/$tournamentId/reglamento",
)({
  component: Ruleset,
  head: () => ({
    meta: [
      {
        title: "Reglamento · Torneo · BasquetApp",
      },
    ],
  }),
})

function Ruleset() {
  const { orgSlug, tournamentId } = Route.useParams()
  const { user } = useAuth()
  const { data: organization } = useSuspenseQuery(
    organizationQueryOptions(orgSlug),
  )
  return (
    <RulesetTab
      orgSlug={orgSlug}
      tournamentId={tournamentId}
      canManage={canManageOrganization(organization.roles, user)}
    />
  )
}
