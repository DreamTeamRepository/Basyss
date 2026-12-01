import { useQuery } from "@tanstack/react-query"
import type { ColumnDef } from "@tanstack/react-table"
import { Shield } from "lucide-react"
import { useMemo } from "react"

import type { RegistrationPublic } from "@/client"
import {
  DataTable,
  type DataTableFeatures,
} from "@/components/Common/DataTable"
import { PendingRows } from "@/components/People/PageStates"
import { registrationsQueryOptions } from "./queries"
import RegisterTeams from "./RegisterTeams"
import RemoveRegistration from "./RemoveRegistration"

interface RegistrationsTabProps {
  orgSlug: string
  tournamentId: string
  tournamentName: string
  canManage: boolean
}

const getColumns = (
  orgSlug: string,
  tournamentName: string,
  canManage: boolean,
): ColumnDef<DataTableFeatures, RegistrationPublic>[] => [
  {
    id: "team",
    header: "Equipo",
    cell: ({ row }) => (
      <span className="font-medium">{row.original.team.name}</span>
    ),
  },
  {
    id: "short_name",
    header: "Sigla",
    cell: ({ row }) => (
      <span className="font-semibold tabular">
        {row.original.team.short_name}
      </span>
    ),
  },
  ...(canManage
    ? [
        {
          id: "actions",
          header: () => <span className="sr-only">Acciones</span>,
          cell: ({ row }) => (
            <div className="flex justify-end">
              <RemoveRegistration
                orgSlug={orgSlug}
                tournamentName={tournamentName}
                registration={row.original}
              />
            </div>
          ),
        } satisfies ColumnDef<DataTableFeatures, RegistrationPublic>,
      ]
    : []),
]

const EMPTY: RegistrationPublic[] = []

/** La pestaña Equipos del torneo: los inscriptos y, para el administrador, la inscripción. */
const RegistrationsTab = ({
  orgSlug,
  tournamentId,
  tournamentName,
  canManage,
}: RegistrationsTabProps) => {
  const { data, isPending } = useQuery(
    registrationsQueryOptions(orgSlug, tournamentId),
  )
  const columns = useMemo(
    () => getColumns(orgSlug, tournamentName, canManage),
    [orgSlug, tournamentName, canManage],
  )
  const registrations = data?.data ?? EMPTY
  const registeredTeamIds = useMemo(
    () => new Set(registrations.map((registration) => registration.team.id)),
    [registrations],
  )

  return (
    <section
      aria-labelledby="registrations-title"
      className="flex flex-col gap-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 id="registrations-title" className="text-base font-semibold">
            Equipos inscriptos
          </h2>
          <p className="text-sm text-muted-foreground" aria-live="polite">
            {isPending
              ? "Cargando…"
              : registrations.length === 1
                ? "1 equipo"
                : `${registrations.length} equipos`}
          </p>
        </div>
        {canManage && (
          <RegisterTeams
            orgSlug={orgSlug}
            tournamentId={tournamentId}
            tournamentName={tournamentName}
            registeredTeamIds={registeredTeamIds}
          />
        )}
      </div>

      {isPending ? (
        <PendingRows />
      ) : registrations.length === 0 ? (
        <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed px-4 py-16 text-center">
          <Shield className="size-8 text-muted-foreground" aria-hidden />
          <p className="font-semibold">Todavía no hay equipos inscriptos</p>
          <p className="max-w-sm text-sm text-muted-foreground">
            {canManage
              ? "Inscribí los equipos de la organización que juegan este torneo."
              : "El administrador de la organización todavía no inscribió equipos."}
          </p>
        </div>
      ) : (
        <DataTable columns={columns} data={registrations} />
      )}
    </section>
  )
}

export default RegistrationsTab
