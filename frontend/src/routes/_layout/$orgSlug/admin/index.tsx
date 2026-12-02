import { useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"

import MyGames from "@/components/Games/MyGames"
import MyRosters from "@/components/Rosters/MyRosters"
import { Badge } from "@/components/ui/badge"
import { organizationQueryOptions } from "@/hooks/useOrganizations"
import { roleLabel } from "@/lib/roles"

export const Route = createFileRoute("/_layout/$orgSlug/admin/")({
  component: OrganizationHome,
  head: () => ({
    meta: [
      {
        title: "Organización · Basyss",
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

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-2">
        <h1 className="text-2xl font-bold tracking-tight">
          {organization.name}
        </h1>
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-sm text-muted-foreground">
            {organization.roles.length > 1 ? "Tus roles:" : "Tu rol:"}
          </span>
          {organization.roles.length ? (
            organization.roles.map((role) => (
              <Badge key={role} variant="secondary">
                {roleLabel(role)}
              </Badge>
            ))
          ) : (
            <Badge variant="outline">Administrador de la plataforma</Badge>
          )}
        </div>
      </div>
      {(organization.roles.includes("referee") ||
        organization.roles.includes("scorekeeper")) && (
        <MyGames orgSlug={orgSlug} />
      )}
      {organization.roles.includes("delegate") && (
        <MyRosters orgSlug={orgSlug} />
      )}
    </div>
  )
}
