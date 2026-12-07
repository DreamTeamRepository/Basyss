import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"

import SponsorTab from "@/components/Tournaments/SponsorTab"
import useAuth from "@/hooks/useAuth"
import { organizationQueryOptions } from "@/hooks/useOrganizations"
import { hasFeature } from "@/lib/plan"
import { canManageOrganization } from "@/lib/roles"

/** El sponsor del torneo (E11.3): lo carga el administrador, si el plan lo incluye. */
export const Route = createFileRoute(
  "/_layout/$orgSlug/admin/torneos/$tournamentId/sponsor",
)({
  component: Sponsor,
  head: () => ({
    meta: [
      {
        title: "Sponsor · Torneo · BasquetApp",
      },
    ],
  }),
})

function Sponsor() {
  const { orgSlug, tournamentId } = Route.useParams()
  const { user } = useAuth()
  // El layout de la organización ya la cargó.
  const { data: organization } = useSuspenseQuery(
    organizationQueryOptions(orgSlug),
  )
  if (!canManageOrganization(organization.roles, user)) {
    return (
      <p className="text-sm text-muted-foreground">
        El sponsor del torneo lo carga el administrador de la organización.
      </p>
    )
  }
  return (
    <SponsorTab
      orgSlug={orgSlug}
      tournamentId={tournamentId}
      enabled={hasFeature(organization, "sponsor")}
    />
  )
}
