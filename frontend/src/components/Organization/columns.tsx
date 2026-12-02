import type { ColumnDef } from "@tanstack/react-table"

import type { InvitationPublic, MemberPublic } from "@/client"
import type { DataTableFeatures } from "@/components/Common/DataTable"
import { Badge } from "@/components/ui/badge"
import { formatDate } from "@/lib/dates"
import { INVITATION_STATUS_LABELS } from "@/lib/invitations"
import { roleLabel } from "@/lib/roles"
import { cn } from "@/lib/utils"
import RemoveMember from "./RemoveMember"
import RevokeInvitation from "./RevokeInvitation"

export type MemberRow = MemberPublic & { isCurrentUser: boolean }

export const getMemberColumns = (
  orgSlug: string,
): ColumnDef<DataTableFeatures, MemberRow>[] => [
  {
    accessorKey: "full_name",
    header: "Nombre y apellido",
    cell: ({ row }) => {
      const fullName = row.original.full_name
      return (
        <div className="flex items-center gap-2">
          <span
            className={cn("font-medium", !fullName && "text-muted-foreground")}
          >
            {fullName || "Sin nombre"}
          </span>
          {row.original.isCurrentUser && (
            <Badge variant="outline" className="text-xs">
              Vos
            </Badge>
          )}
        </div>
      )
    },
  },
  {
    accessorKey: "email",
    header: "Email",
    cell: ({ row }) => (
      <span className="text-muted-foreground">{row.original.email}</span>
    ),
  },
  {
    accessorKey: "role",
    header: "Rol",
    cell: ({ row }) => (
      <Badge variant="secondary">{roleLabel(row.original.role)}</Badge>
    ),
  },
  {
    accessorKey: "created_at",
    header: "Desde",
    cell: ({ row }) => formatDate(row.original.created_at),
  },
  {
    id: "actions",
    header: () => <span className="sr-only">Acciones</span>,
    cell: ({ row }) => (
      <div className="flex justify-end">
        <RemoveMember orgSlug={orgSlug} member={row.original} />
      </div>
    ),
  },
]

export const getInvitationColumns = (
  orgSlug: string,
): ColumnDef<DataTableFeatures, InvitationPublic>[] => [
  {
    accessorKey: "email",
    header: "Email",
    cell: ({ row }) => (
      <span className="font-medium">{row.original.email}</span>
    ),
  },
  {
    accessorKey: "role",
    header: "Rol",
    cell: ({ row }) => (
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
        <Badge variant="secondary">{roleLabel(row.original.role)}</Badge>
        {row.original.team_name && (
          <span className="text-muted-foreground text-xs">
            de {row.original.team_name}
          </span>
        )}
      </div>
    ),
  },
  {
    accessorKey: "status",
    header: "Estado",
    cell: ({ row }) => {
      const { status } = row.original
      return (
        <Badge variant={status === "pending" ? "warning" : "outline"}>
          {INVITATION_STATUS_LABELS[status]}
        </Badge>
      )
    },
  },
  {
    accessorKey: "created_at",
    header: "Enviada",
    cell: ({ row }) => formatDate(row.original.created_at),
  },
  {
    accessorKey: "expires_at",
    header: "Vence",
    cell: ({ row }) =>
      row.original.status === "pending" ? (
        formatDate(row.original.expires_at)
      ) : (
        <span className="text-muted-foreground">—</span>
      ),
  },
  {
    id: "actions",
    header: () => <span className="sr-only">Acciones</span>,
    cell: ({ row }) =>
      row.original.status === "pending" ? (
        <div className="flex justify-end">
          <RevokeInvitation orgSlug={orgSlug} invitation={row.original} />
        </div>
      ) : null,
  },
]
