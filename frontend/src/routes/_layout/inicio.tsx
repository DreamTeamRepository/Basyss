import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link as RouterLink } from "@tanstack/react-router"
import { Building2 } from "lucide-react"

import type { MyOrganization } from "@/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { Skeleton } from "@/components/ui/skeleton"
import useAuth from "@/hooks/useAuth"
import { myOrganizationsQueryOptions } from "@/hooks/useOrganizations"
import { roleLabel } from "@/lib/roles"

export const Route = createFileRoute("/_layout/inicio")({
  component: Dashboard,
  head: () => ({
    meta: [
      {
        title: "Inicio · Basyss",
      },
    ],
  }),
})

function Dashboard() {
  const { user: currentUser } = useAuth()

  return (
    <div className="flex flex-col gap-8">
      <div>
        <h1 className="text-2xl truncate max-w-sm">
          Qué bueno verte, {currentUser?.full_name || currentUser?.email} 👋
        </h1>
        <p className="text-muted-foreground">¡Hola de nuevo!</p>
      </div>

      <section
        aria-labelledby="my-organizations"
        className="flex flex-col gap-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="my-organizations" className="text-lg font-semibold">
            Tus organizaciones
          </h2>
          {currentUser?.is_superuser && (
            <Button variant="outline" size="sm" asChild>
              <RouterLink to="/plataforma">
                <Building2 />
                Organizaciones
              </RouterLink>
            </Button>
          )}
        </div>
        <MyOrganizations />
      </section>
    </div>
  )
}

function MyOrganizations() {
  const { data: organizations, isPending } = useQuery(
    myOrganizationsQueryOptions(),
  )

  if (isPending) {
    return (
      <div
        className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3"
        aria-busy="true"
      >
        {Array.from({ length: 3 }).map((_, index) => (
          <Skeleton key={index} className="h-28 rounded-xl" />
        ))}
      </div>
    )
  }

  if (!organizations?.length) {
    return (
      <p className="text-muted-foreground">
        Todavía no sos parte de ninguna organización. Pedile una invitación al
        administrador de tu liga.
      </p>
    )
  }

  return (
    <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {organizations.map((organization) => (
        <li key={organization.id}>
          <OrganizationCard organization={organization} />
        </li>
      ))}
    </ul>
  )
}

function OrganizationCard({ organization }: { organization: MyOrganization }) {
  return (
    <RouterLink
      to="/$orgSlug/admin"
      params={{ orgSlug: organization.slug }}
      className="block h-full rounded-xl focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
    >
      <Card className="h-full gap-3 transition-colors hover:bg-accent">
        <CardHeader>
          <CardTitle className="truncate">{organization.name}</CardTitle>
          <CardDescription className="truncate">
            /{organization.slug}
          </CardDescription>
        </CardHeader>
        <div className="flex flex-wrap gap-1.5 px-6">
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
      </Card>
    </RouterLink>
  )
}
