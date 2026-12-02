import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { MapPin } from "lucide-react"
import { useMemo } from "react"

import { DataTable } from "@/components/Common/DataTable"
import { PendingRows } from "@/components/People/PageStates"
import { getVenueColumns } from "@/components/Venues/columns"
import { venuesQueryOptions } from "@/components/Venues/queries"
import VenueDialog from "@/components/Venues/VenueDialog"
import useAuth from "@/hooks/useAuth"
import { organizationQueryOptions } from "@/hooks/useOrganizations"
import { canManageOrganization } from "@/lib/roles"

export const Route = createFileRoute("/_layout/$orgSlug/admin/sedes")({
  component: Venues,
  head: () => ({
    meta: [
      {
        title: "Sedes · Basyss",
      },
    ],
  }),
})

function Venues() {
  const { orgSlug } = Route.useParams()
  const { user } = useAuth()
  // El layout de la organización ya la cargó.
  const { data: organization } = useSuspenseQuery(
    organizationQueryOptions(orgSlug),
  )
  // Las ve cualquier miembro; las gestiona el administrador.
  const canManage = canManageOrganization(organization.roles, user)

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Sedes</h1>
          <p className="text-muted-foreground">
            Las canchas donde {organization.name} programa sus partidos
          </p>
        </div>
        {canManage && <VenueDialog orgSlug={orgSlug} />}
      </div>

      <VenuesTable orgSlug={orgSlug} canManage={canManage} />
    </div>
  )
}

function VenuesTable({
  orgSlug,
  canManage,
}: {
  orgSlug: string
  canManage: boolean
}) {
  const { data, isPending } = useQuery(venuesQueryOptions(orgSlug))
  const columns = useMemo(
    () => getVenueColumns(orgSlug, canManage),
    [orgSlug, canManage],
  )

  if (isPending) return <PendingRows />

  const venues = data?.data ?? []
  if (venues.length === 0) {
    return (
      <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed py-16 text-center">
        <MapPin className="size-8 text-muted-foreground" aria-hidden />
        <p className="font-semibold">Todavía no hay sedes</p>
        <p className="max-w-sm text-sm text-muted-foreground">
          {canManage
            ? "Cargá las canchas donde se juega para poder programar los partidos."
            : "El administrador de la organización todavía no cargó las canchas donde se juega."}
        </p>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm text-muted-foreground" aria-live="polite">
        {venues.length === 1 ? "1 sede" : `${venues.length} sedes`}
      </p>
      <DataTable columns={columns} data={venues} />
    </div>
  )
}
