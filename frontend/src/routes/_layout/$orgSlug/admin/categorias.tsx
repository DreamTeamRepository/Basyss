import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { useMemo } from "react"

import { DataTable } from "@/components/Common/DataTable"
import CategoryDialog from "@/components/Competition/CategoryDialog"
import { getCategoryColumns } from "@/components/Competition/columns"
import { categoriesQueryOptions } from "@/components/Competition/queries"
import { PendingRows } from "@/components/People/PageStates"
import useAuth from "@/hooks/useAuth"
import { organizationQueryOptions } from "@/hooks/useOrganizations"
import { canManageOrganization } from "@/lib/roles"

export const Route = createFileRoute("/_layout/$orgSlug/admin/categorias")({
  component: Categories,
  head: () => ({
    meta: [
      {
        title: "Categorías · Basyss",
      },
    ],
  }),
})

function Categories() {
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
          <h1 className="text-2xl font-bold tracking-tight">Categorías</h1>
          <p className="text-muted-foreground">
            Las divisiones de los torneos de {organization.name} por edad, nivel
            y rama
          </p>
        </div>
        {canManage && <CategoryDialog orgSlug={orgSlug} />}
      </div>
      <CategoriesTable orgSlug={orgSlug} canManage={canManage} />
    </div>
  )
}

function CategoriesTable({
  orgSlug,
  canManage,
}: {
  orgSlug: string
  canManage: boolean
}) {
  const { data, isPending } = useQuery(categoriesQueryOptions(orgSlug))
  const columns = useMemo(
    () => getCategoryColumns(orgSlug, canManage),
    [orgSlug, canManage],
  )

  if (isPending) return <PendingRows />

  const categories = data?.data ?? []
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm text-muted-foreground" aria-live="polite">
        {categories.length === 0
          ? canManage
            ? "Todavía no hay categorías: creá la primera, por ejemplo U13 femenino."
            : "Todavía no hay categorías."
          : categories.length === 1
            ? "1 categoría"
            : `${categories.length} categorías`}
      </p>
      <DataTable columns={columns} data={categories} />
    </div>
  )
}
