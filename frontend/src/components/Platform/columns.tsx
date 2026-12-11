import { Link as RouterLink } from "@tanstack/react-router"
import type { ColumnDef } from "@tanstack/react-table"

import type { OrganizationPublic } from "@/client"
import type { DataTableFeatures } from "@/components/Common/DataTable"
import { Badge } from "@/components/ui/badge"
import { formatCity } from "@/lib/geo"
import DemoToggle from "./DemoToggle"
import EditOrganization from "./EditOrganization"
import PlanSelect from "./PlanSelect"
import ToggleOrganization from "./ToggleOrganization"

export const columns: ColumnDef<DataTableFeatures, OrganizationPublic>[] = [
  {
    // El identificador va debajo del nombre (no en su columna): con la ciudad y
    // Editar, la tabla entra entera a 1440 px.
    accessorKey: "name",
    header: "Nombre",
    cell: ({ row }) => (
      <div className="flex flex-col">
        <RouterLink
          to="/$orgSlug/admin"
          params={{ orgSlug: row.original.slug }}
          className="font-medium underline-offset-4 hover:underline"
        >
          {row.original.name}
        </RouterLink>
        <span className="text-xs font-normal text-muted-foreground">
          /{row.original.slug}
        </span>
      </div>
    ),
  },
  {
    id: "city",
    header: "Ciudad",
    cell: ({ row }) =>
      formatCity(row.original) ?? (
        <span className="text-muted-foreground">Sin ciudad</span>
      ),
  },
  {
    id: "plan",
    header: "Plan",
    cell: ({ row }) => <PlanSelect organization={row.original} />,
  },
  {
    accessorKey: "is_active",
    header: "Estado",
    cell: ({ row }) => (
      <Badge variant={row.original.is_active ? "success" : "outline"}>
        {row.original.is_active ? "Activa" : "Inactiva"}
      </Badge>
    ),
  },
  {
    id: "is_demo",
    header: "Demo",
    cell: ({ row }) => <DemoToggle organization={row.original} />,
  },
  {
    id: "actions",
    header: () => <span className="sr-only">Acciones</span>,
    cell: ({ row }) => (
      <div className="flex justify-end gap-1">
        <EditOrganization organization={row.original} />
        <ToggleOrganization organization={row.original} />
      </div>
    ),
  },
]
