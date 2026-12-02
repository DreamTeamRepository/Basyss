import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"

import FormatTab from "@/components/Formats/FormatTab"
import useAuth from "@/hooks/useAuth"
import { organizationQueryOptions } from "@/hooks/useOrganizations"
import { canManageOrganization } from "@/lib/roles"

export const Route = createFileRoute(
  "/_layout/$orgSlug/admin/torneos/$tournamentId/formato",
)({
  component: Format,
  head: () => ({
    meta: [
      {
        title: "Formato · Torneo · BasquetApp",
      },
    ],
  }),
})

function Format() {
  const { orgSlug, tournamentId } = Route.useParams()
  const { user } = useAuth()
  const { data: organization } = useSuspenseQuery(
    organizationQueryOptions(orgSlug),
  )
  return (
    <FormatTab
      orgSlug={orgSlug}
      tournamentId={tournamentId}
      canManage={canManageOrganization(organization.roles, user)}
    />
  )
}
