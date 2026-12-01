import type { ColumnDef } from "@tanstack/react-table"
import { ExternalLink } from "lucide-react"

import type { VenuePublic } from "@/client"
import type { DataTableFeatures } from "@/components/Common/DataTable"
import DeleteVenue from "./DeleteVenue"
import VenueDialog from "./VenueDialog"

export const getVenueColumns = (
  orgSlug: string,
  canManage: boolean,
): ColumnDef<DataTableFeatures, VenuePublic>[] => [
  {
    accessorKey: "name",
    header: "Nombre",
    cell: ({ row }) => <span className="font-medium">{row.original.name}</span>,
  },
  {
    accessorKey: "address",
    header: "Dirección",
    cell: ({ row }) => row.original.address,
  },
  {
    id: "place",
    header: "Localidad",
    cell: ({ row }) => (
      <span>
        {row.original.city}
        <span className="text-muted-foreground">, {row.original.province}</span>
      </span>
    ),
  },
  {
    id: "map",
    header: "Mapa",
    cell: ({ row }) =>
      row.original.maps_url ? (
        <a
          href={row.original.maps_url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 font-medium underline-offset-4 hover:underline"
        >
          Ver mapa
          <ExternalLink className="size-3.5" aria-hidden />
          <span className="sr-only">
            de {row.original.name} (se abre en otra pestaña)
          </span>
        </a>
      ) : (
        <span className="text-muted-foreground">
          —<span className="sr-only">Sin link del mapa</span>
        </span>
      ),
  },
  ...(canManage
    ? [
        {
          id: "actions",
          header: () => <span className="sr-only">Acciones</span>,
          cell: ({ row }) => (
            <div className="flex justify-end gap-1">
              <VenueDialog orgSlug={orgSlug} venue={row.original} />
              <DeleteVenue orgSlug={orgSlug} venue={row.original} />
            </div>
          ),
        } satisfies ColumnDef<DataTableFeatures, VenuePublic>,
      ]
    : []),
]
