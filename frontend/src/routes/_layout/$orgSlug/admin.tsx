import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Outlet } from "@tanstack/react-router"

import ErrorComponent from "@/components/Common/ErrorComponent"
import NotFound from "@/components/Common/NotFound"
import { Skeleton } from "@/components/ui/skeleton"
import { isNotFound, organizationQueryOptions } from "@/hooks/useOrganizations"

export const Route = createFileRoute("/_layout/$orgSlug/admin")({
  component: OrganizationLayout,
})

function OrganizationLayout() {
  const { orgSlug } = Route.useParams()
  const { isPending, error } = useQuery(organizationQueryOptions(orgSlug))

  if (isPending) {
    return (
      <div className="flex flex-col gap-4" aria-busy="true">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-4 w-48" />
      </div>
    )
  }

  if (error) {
    // No existe o no sos miembro: el backend no distingue a propósito.
    return isNotFound(error) ? <NotFound /> : <ErrorComponent />
  }

  return <Outlet />
}
