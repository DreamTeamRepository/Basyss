import type { ColumnDef } from "@tanstack/react-table"

import type { TeamPublic } from "@/client"
import type { DataTableFeatures } from "@/components/Common/DataTable"
import DeleteTeam from "./DeleteTeam"
import TeamDelegates from "./TeamDelegates"
import TeamDelegatesCell from "./TeamDelegatesCell"
import TeamDialog from "./TeamDialog"

export const getTeamColumns = (
  orgSlug: string,
  canManage: boolean,
): ColumnDef<DataTableFeatures, TeamPublic>[] => [
  {
    accessorKey: "name",
    header: "Nombre",
    cell: ({ row }) => <span className="font-medium">{row.original.name}</span>,
  },
  {
    accessorKey: "short_name",
    header: "Sigla",
    cell: ({ row }) => (
      <span className="font-semibold tabular">{row.original.short_name}</span>
    ),
  },
  {
    id: "delegates",
    header: "Delegados",
    cell: ({ row }) => (
      <TeamDelegatesCell
        orgSlug={orgSlug}
        team={row.original}
        canManage={canManage}
      />
    ),
  },
  ...(canManage
    ? [
        {
          id: "actions",
          header: () => <span className="sr-only">Acciones</span>,
          cell: ({ row }) => (
            <div className="flex justify-end gap-1">
              <TeamDelegates orgSlug={orgSlug} team={row.original} />
              <TeamDialog orgSlug={orgSlug} team={row.original} />
              <DeleteTeam orgSlug={orgSlug} team={row.original} />
            </div>
          ),
        } satisfies ColumnDef<DataTableFeatures, TeamPublic>,
      ]
    : []),
]
