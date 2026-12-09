import { useQuery } from "@tanstack/react-query"
import type { ColumnDef } from "@tanstack/react-table"

import {
  CategoriesService,
  type CategoryPublic,
  type SeasonPublic,
  SeasonsService,
} from "@/client"
import type { DataTableFeatures } from "@/components/Common/DataTable"
import { Badge } from "@/components/ui/badge"
import {
  CATEGORY_GENDER_LABELS,
  formatAgeRange,
  formatSeasonPeriod,
} from "@/lib/competition"
import {
  rankingCategoriesQueryOptions,
  rankingCategoryLabel,
} from "@/lib/ranking"
import CategoryDialog from "./CategoryDialog"
import ConfirmDelete from "./ConfirmDelete"
import { categoriesKey, seasonsKey } from "./queries"
import SeasonDialog from "./SeasonDialog"

const Empty = ({ label }: { label: string }) => (
  <span className="text-muted-foreground">
    —<span className="sr-only">{label}</span>
  </span>
)

const actionsHeader = () => <span className="sr-only">Acciones</span>

export const getSeasonColumns = (
  orgSlug: string,
  canManage: boolean,
): ColumnDef<DataTableFeatures, SeasonPublic>[] => [
  {
    id: "name",
    header: "Temporada",
    cell: ({ row }) => <span className="font-medium">{row.original.name}</span>,
  },
  {
    id: "period",
    header: "Período",
    cell: ({ row }) =>
      formatSeasonPeriod(row.original) ?? <Empty label="Sin fechas" />,
  },
  ...(canManage
    ? [
        {
          id: "actions",
          header: actionsHeader,
          cell: ({ row }) => (
            <div className="flex justify-end gap-1">
              <SeasonDialog orgSlug={orgSlug} season={row.original} />
              <ConfirmDelete
                kind="temporada"
                name={row.original.name}
                queryKey={seasonsKey(orgSlug)}
                onDelete={() =>
                  SeasonsService.deleteSeason({
                    path: { org_slug: orgSlug, season_id: row.original.id },
                  })
                }
              />
            </div>
          ),
        } satisfies ColumnDef<DataTableFeatures, SeasonPublic>,
      ]
    : []),
]

export const getCategoryColumns = (
  orgSlug: string,
  canManage: boolean,
): ColumnDef<DataTableFeatures, CategoryPublic>[] => [
  {
    id: "name",
    header: "Categoría",
    cell: ({ row }) => <span className="font-medium">{row.original.name}</span>,
  },
  {
    id: "gender",
    header: "Rama",
    cell: ({ row }) => (
      <Badge variant="secondary">
        {CATEGORY_GENDER_LABELS[row.original.gender]}
      </Badge>
    ),
  },
  {
    id: "age",
    header: "Edad",
    cell: ({ row }) =>
      formatAgeRange(row.original) ?? <Empty label="Sin límite de edad" />,
  },
  {
    id: "ranking",
    header: "Categoría de ranking",
    cell: ({ row }) => (
      <RankingCategoryName id={row.original.ranking_category_id ?? null} />
    ),
  },
  ...(canManage
    ? [
        {
          id: "actions",
          header: actionsHeader,
          cell: ({ row }) => (
            <div className="flex justify-end gap-1">
              <CategoryDialog orgSlug={orgSlug} category={row.original} />
              <ConfirmDelete
                kind="categoría"
                name={row.original.name}
                queryKey={categoriesKey(orgSlug)}
                onDelete={() =>
                  CategoriesService.deleteCategory({
                    path: { org_slug: orgSlug, category_id: row.original.id },
                  })
                }
              />
            </div>
          ),
        } satisfies ColumnDef<DataTableFeatures, CategoryPublic>,
      ]
    : []),
]

/** La categoría de ranking asociada (ADR 0014), del catálogo de la plataforma. */
function RankingCategoryName({ id }: { id: string | null }) {
  const { data } = useQuery({
    ...rankingCategoriesQueryOptions(),
    enabled: Boolean(id),
  })
  if (!id) return <Empty label="Ninguna" />
  const category = data?.find((c) => c.id === id)
  return category ? rankingCategoryLabel(category) : null
}
