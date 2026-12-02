import { Link as RouterLink } from "@tanstack/react-router"
import type { ColumnDef } from "@tanstack/react-table"
import { TriangleAlert } from "lucide-react"

import type { OrgPersonPublic, PersonRole } from "@/client"
import type { DataTableFeatures } from "@/components/Common/DataTable"
import { Badge } from "@/components/ui/badge"
import {
  ageFrom,
  formatDocument,
  PERSON_ROLE_LABELS,
  sortName,
} from "@/lib/people"
import PersonAvatar from "./PersonAvatar"

export const RoleBadges = ({ roles }: { roles: PersonRole[] }) => (
  <div className="flex flex-wrap gap-1">
    {roles.map((role) => (
      <Badge key={role} variant="secondary">
        {PERSON_ROLE_LABELS[role]}
      </Badge>
    ))}
  </div>
)

export const MinorBadge = () => (
  <Badge variant="outline" title="Menor de 18 años">
    Menor
  </Badge>
)

export const ConsentAlert = () => (
  <Badge variant="destructive">
    <TriangleAlert aria-hidden />
    Falta consentimiento
  </Badge>
)

export const getPeopleColumns = (
  orgSlug: string,
  showDocument: boolean,
): ColumnDef<DataTableFeatures, OrgPersonPublic>[] => [
  {
    id: "name",
    header: "Apellido y nombre",
    cell: ({ row }) => (
      <div className="flex items-center gap-3">
        <PersonAvatar person={row.original} />
        <RouterLink
          to="/$orgSlug/admin/personas/$personId"
          params={{ orgSlug, personId: row.original.person_id }}
          className="font-medium underline-offset-4 hover:underline"
        >
          {sortName(row.original)}
        </RouterLink>
      </div>
    ),
  },
  {
    id: "roles",
    header: "Roles",
    cell: ({ row }) => <RoleBadges roles={row.original.roles} />,
  },
  {
    id: "age",
    header: "Edad",
    cell: ({ row }) => {
      const age = ageFrom(row.original.birth_date)
      return (
        <div className="flex items-center gap-2">
          {age === null ? (
            <span className="text-muted-foreground">
              —<span className="sr-only">Sin fecha de nacimiento</span>
            </span>
          ) : (
            <span>{age} años</span>
          )}
          {row.original.is_minor && <MinorBadge />}
        </div>
      )
    },
  },
  ...(showDocument
    ? [
        {
          id: "document",
          header: "Documento",
          cell: ({ row }) =>
            formatDocument(
              row.original.document_type,
              row.original.document_number,
            ) ?? <span className="text-muted-foreground">—</span>,
        } satisfies ColumnDef<DataTableFeatures, OrgPersonPublic>,
      ]
    : []),
  {
    id: "alerts",
    header: () => <span className="sr-only">Avisos</span>,
    cell: ({ row }) =>
      row.original.needs_consent ? (
        <div className="flex justify-end">
          <ConsentAlert />
        </div>
      ) : null,
  },
]
