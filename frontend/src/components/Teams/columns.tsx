import type { ColumnDef } from "@tanstack/react-table"

import type { TeamPublic } from "@/client"
import type { DataTableFeatures } from "@/components/Common/DataTable"
import TeamCrest from "@/components/Public/TeamCrest"
import DeleteTeam from "./DeleteTeam"
import TeamBrandDialog from "./TeamBrandDialog"
import TeamDelegates from "./TeamDelegates"
import TeamDelegatesCell from "./TeamDelegatesCell"
import TeamDialog from "./TeamDialog"

export const getTeamColumns = (
  orgSlug: string,
  canManage: boolean,
  /** Los equipos que delega el usuario: puede cambiarles el escudo. */
  delegatedIds: ReadonlySet<string> = new Set(),
): ColumnDef<DataTableFeatures, TeamPublic>[] => [
  {
    accessorKey: "name",
    header: "Nombre",
    cell: ({ row }) => (
      <span className="flex items-center gap-2">
        <TeamCrest
          name={row.original.name}
          shortName={row.original.short_name}
          brand={row.original.brand}
          size="sm"
        />
        <span className="font-medium">{row.original.name}</span>
      </span>
    ),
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
              <TeamBrandDialog orgSlug={orgSlug} team={row.original} />
              <TeamDialog orgSlug={orgSlug} team={row.original} />
              <DeleteTeam orgSlug={orgSlug} team={row.original} />
            </div>
          ),
        } satisfies ColumnDef<DataTableFeatures, TeamPublic>,
      ]
    : delegatedIds.size > 0
      ? [
          {
            id: "actions",
            header: () => <span className="sr-only">Acciones</span>,
            cell: ({ row }) =>
              delegatedIds.has(row.original.id) ? (
                <div className="flex justify-end gap-1">
                  <TeamBrandDialog orgSlug={orgSlug} team={row.original} />
                </div>
              ) : null,
          } satisfies ColumnDef<DataTableFeatures, TeamPublic>,
        ]
      : []),
]
