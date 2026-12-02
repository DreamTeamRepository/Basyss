import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { useMemo } from "react"

import { DataTable } from "@/components/Common/DataTable"
import { getSeasonColumns } from "@/components/Competition/columns"
import { seasonsQueryOptions } from "@/components/Competition/queries"
import SeasonDialog from "@/components/Competition/SeasonDialog"
import { PendingRows } from "@/components/People/PageStates"
import useAuth from "@/hooks/useAuth"
import { organizationQueryOptions } from "@/hooks/useOrganizations"
import { canManageOrganization } from "@/lib/roles"

export const Route = createFileRoute("/_layout/$orgSlug/admin/temporadas")({
  component: Seasons,
  head: () => ({
    meta: [
      {
        title: "Temporadas · Basyss",
      },
    ],
  }),
})

function Seasons() {
  const { orgSlug } = Route.useParams()
  const { user } = useAuth()
  // El layout de la organización ya la cargó.
  const { data: organization } = useSuspenseQuery(
    organizationQueryOptions(orgSlug),
  )
  const canManage = canManageOrganization(organization.roles, user)

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Temporadas</h1>
          <p className="text-muted-foreground">
            Los períodos en que {organization.name} agrupa sus torneos
          </p>
        </div>
        {canManage && <SeasonDialog orgSlug={orgSlug} />}
      </div>
      <SeasonsTable orgSlug={orgSlug} canManage={canManage} />
    </div>
  )
}

function SeasonsTable({
  orgSlug,
  canManage,
}: {
  orgSlug: string
  canManage: boolean
}) {
  const { data, isPending } = useQuery(seasonsQueryOptions(orgSlug))
  const columns = useMemo(
    () => getSeasonColumns(orgSlug, canManage),
    [orgSlug, canManage],
  )

  if (isPending) return <PendingRows />

  const seasons = data?.data ?? []
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm text-muted-foreground" aria-live="polite">
        {seasons.length === 0
          ? canManage
            ? "Todavía no hay temporadas: creá la primera, por ejemplo 2027."
            : "Todavía no hay temporadas."
          : seasons.length === 1
            ? "1 temporada"
            : `${seasons.length} temporadas`}
      </p>
      <DataTable columns={columns} data={seasons} />
    </div>
  )
}
