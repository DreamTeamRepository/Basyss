import { Link as RouterLink } from "@tanstack/react-router"
import type { ColumnDef } from "@tanstack/react-table"

import type { TournamentPublic } from "@/client"
import type { DataTableFeatures } from "@/components/Common/DataTable"
import { countChanges, rulesetSummary } from "@/lib/ruleset"

export const getTournamentColumns = (
  orgSlug: string,
): ColumnDef<DataTableFeatures, TournamentPublic>[] => [
  {
    accessorKey: "name",
    header: "Nombre",
    cell: ({ row }) => (
      <RouterLink
        to="/$orgSlug/admin/torneos/$tournamentId"
        params={{ orgSlug, tournamentId: row.original.id }}
        className="font-medium underline-offset-4 hover:underline"
      >
        {row.original.name}
      </RouterLink>
    ),
  },
  {
    id: "season",
    header: "Temporada",
    cell: ({ row }) => (
      <span className="tabular">{row.original.season.name}</span>
    ),
  },
  {
    id: "category",
    header: "Categoría",
    cell: ({ row }) => row.original.category.name,
  },
  {
    id: "ruleset",
    header: "Reglamento",
    cell: ({ row }) => {
      const changes = countChanges(row.original.ruleset)
      return (
        <span className={changes ? undefined : "text-muted-foreground"}>
          {rulesetSummary(changes)}
        </span>
      )
    },
  },
]
