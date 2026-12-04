import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"

import { OrgHome } from "@/components/Home/OrgHome"
import { organizationQueryOptions } from "@/hooks/useOrganizations"

export const Route = createFileRoute("/_layout/$orgSlug/admin/")({
  component: OrganizationHome,
  head: () => ({
    meta: [
      {
        title: "Inicio · Basyss",
      },
    ],
  }),
})

function OrganizationHome() {
  const { orgSlug } = Route.useParams()
  // El layout de la organización ya la cargó.
  const { data: organization } = useSuspenseQuery(
    organizationQueryOptions(orgSlug),
  )
  return <OrgHome organization={organization} />
}
