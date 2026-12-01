import type { ColumnDef } from "@tanstack/react-table"
import { UserRoundCheck } from "lucide-react"

import type { PersonPublic } from "@/client"
import type { DataTableFeatures } from "@/components/Common/DataTable"
import PersonAvatar from "@/components/People/PersonAvatar"
import { Badge } from "@/components/ui/badge"
import { formatDay } from "@/lib/dates"
import { ageFrom, formatDocument, sortName } from "@/lib/people"
import EditPersonIdentity from "./EditPersonIdentity"

export const ClaimedBadge = () => (
  <Badge variant="outline">
    <UserRoundCheck aria-hidden />
    Reclamada
  </Badge>
)

export const platformPeopleColumns: ColumnDef<
  DataTableFeatures,
  PersonPublic
>[] = [
  {
    id: "name",
    header: "Apellido y nombre",
    cell: ({ row }) => (
      <div className="flex items-center gap-3">
        <PersonAvatar person={row.original} />
        <span className="font-medium">{sortName(row.original)}</span>
        {row.original.claimed && <ClaimedBadge />}
      </div>
    ),
  },
  {
    id: "birth_date",
    header: "Nacimiento",
    cell: ({ row }) =>
      `${formatDay(row.original.birth_date)} (${ageFrom(row.original.birth_date)} años)`,
  },
  {
    id: "document",
    header: "Documento",
    cell: ({ row }) =>
      formatDocument(row.original.document_type, row.original.document_number),
  },
  {
    id: "organizations",
    header: "Organizaciones",
    cell: ({ row }) => row.original.organization_count,
  },
  {
    id: "actions",
    header: () => <span className="sr-only">Acciones</span>,
    cell: ({ row }) => (
      <div className="flex justify-end">
        <EditPersonIdentity person={row.original} />
      </div>
    ),
  },
]
