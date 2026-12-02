import { useQuery } from "@tanstack/react-query"
import { Link as RouterLink } from "@tanstack/react-router"
import type { ColumnDef } from "@tanstack/react-table"
import { ArrowLeft, CalendarClock, Users } from "lucide-react"
import { useId, useMemo, useState } from "react"

import type { RosterEntryPublic } from "@/client"
import {
  DataTable,
  type DataTableFeatures,
} from "@/components/Common/DataTable"
import ErrorComponent from "@/components/Common/ErrorComponent"
import { ConsentAlert, MinorBadge } from "@/components/People/columns"
import { PendingRows } from "@/components/People/PageStates"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Label } from "@/components/ui/label"
import { isNotFound } from "@/hooks/useOrganizations"
import { formatDateOnly, formatDayMonth } from "@/lib/dates"
import { sortName } from "@/lib/people"
import AddPlayers from "./AddPlayers"
import { DeleteEntry, EditEntry, LeaveRoster } from "./EntryActions"
import { type RosterRef, rosterQueryOptions } from "./queries"

interface RosterViewProps {
  roster: RosterRef
  /** Si puede borrar entradas cargadas por error: el administrador. */
  isAdmin: boolean
  /** Si puede abrir la ficha de cada persona. */
  canOpenPeople: boolean
}

const JerseyNumber = ({ value }: { value: number | null }) => (
  <span className="inline-flex h-7 w-8 shrink-0 items-center justify-center rounded-sm bg-muted text-sm font-semibold tabular">
    <span aria-hidden>{value ?? "—"}</span>
    <span className="sr-only">
      {value === null ? "Sin camiseta" : `Camiseta ${value}`}
    </span>
  </span>
)

const getColumns = (
  roster: RosterRef,
  canManage: boolean,
  isAdmin: boolean,
  canOpenPeople: boolean,
): ColumnDef<DataTableFeatures, RosterEntryPublic>[] => [
  {
    id: "player",
    header: "Jugador",
    cell: ({ row }) => {
      const entry = row.original
      return (
        <div className="flex min-w-0 items-center gap-3">
          <JerseyNumber value={entry.jersey_number} />
          <div className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-1">
            {canOpenPeople ? (
              <RouterLink
                to="/$orgSlug/admin/personas/$personId"
                params={{ orgSlug: roster.orgSlug, personId: entry.person_id }}
                className="font-medium underline-offset-4 hover:underline"
              >
                {sortName(entry)}
              </RouterLink>
            ) : (
              <span className="font-medium">{sortName(entry)}</span>
            )}
            {entry.needs_consent ? (
              <ConsentAlert />
            ) : (
              entry.is_minor && <MinorBadge />
            )}
          </div>
        </div>
      )
    },
  },
  {
    id: "joined_on",
    header: "Alta",
    cell: ({ row }) => (
      <span className="tabular">{formatDateOnly(row.original.joined_on)}</span>
    ),
  },
  {
    id: "status",
    header: "Estado",
    cell: ({ row }) =>
      row.original.left_on ? (
        <Badge variant="secondary" className="tabular">
          {`De baja desde el ${formatDateOnly(row.original.left_on)}`}
        </Badge>
      ) : (
        <span>Activo</span>
      ),
  },
  ...(canManage
    ? [
        {
          id: "actions",
          header: () => <span className="sr-only">Acciones</span>,
          cell: ({ row }) => (
            <div className="flex justify-end">
              <EditEntry roster={roster} entry={row.original} />
              {row.original.active && (
                <LeaveRoster roster={roster} entry={row.original} />
              )}
              {isAdmin && <DeleteEntry roster={roster} entry={row.original} />}
            </div>
          ),
        } satisfies ColumnDef<DataTableFeatures, RosterEntryPublic>,
      ]
    : []),
]

const EMPTY: RosterEntryPublic[] = []

const BackToRegistrations = ({ roster }: { roster: RosterRef }) => (
  <Button variant="ghost" size="sm" className="-ml-3 w-fit" asChild>
    <RouterLink
      to="/$orgSlug/admin/torneos/$tournamentId/equipos"
      params={{ orgSlug: roster.orgSlug, tournamentId: roster.tournamentId }}
    >
      <ArrowLeft aria-hidden />
      Equipos inscriptos
    </RouterLink>
  </Button>
)

/** El plantel de una inscripción: activos, de baja a pedido, y su gestión. */
const RosterView = ({ roster, isAdmin, canOpenPeople }: RosterViewProps) => {
  const [showInactive, setShowInactive] = useState(false)
  const toggleId = useId()
  const closingId = useId()
  const { data, error, isPending } = useQuery(
    rosterQueryOptions(
      roster.orgSlug,
      roster.tournamentId,
      roster.registrationId,
      showInactive,
    ),
  )
  const canManage = data?.can_manage ?? false
  const columns = useMemo(
    () => getColumns(roster, canManage, isAdmin, canOpenPeople),
    [roster, canManage, isAdmin, canOpenPeople],
  )
  const entries = data?.data ?? EMPTY
  const activePersonIds = useMemo(
    () =>
      new Set(
        entries.filter((entry) => entry.active).map((entry) => entry.person_id),
      ),
    [entries],
  )

  if (error) {
    if (!isNotFound(error)) return <ErrorComponent />
    return (
      <section className="flex flex-col gap-3">
        <BackToRegistrations roster={roster} />
        <h2 className="text-base font-semibold">
          Esa inscripción no está en el torneo
        </h2>
        <p className="text-sm text-muted-foreground">
          Puede que hayan dado de baja al equipo. Buscalo entre los equipos
          inscriptos.
        </p>
      </section>
    )
  }

  if (isPending || !data) {
    return (
      <section className="flex flex-col gap-4">
        <BackToRegistrations roster={roster} />
        <PendingRows />
      </section>
    )
  }

  const { team } = data.registration
  const inactiveCount = entries.length - data.active_count
  const needsConsent = entries.filter(
    (entry) => entry.active && entry.needs_consent,
  ).length
  const closesOn = data.roster_closes_on ?? null

  return (
    <section aria-labelledby="roster-title" className="flex flex-col gap-4">
      <BackToRegistrations roster={roster} />
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          <h2
            id="roster-title"
            className="flex flex-wrap items-center gap-2 text-base font-semibold"
          >
            Plantel de {team.name}
            <span className="text-xs font-semibold text-muted-foreground tabular">
              {team.short_name}
            </span>
          </h2>
          <p className="text-sm text-muted-foreground" aria-live="polite">
            {data.active_count === 1
              ? "1 jugador activo"
              : `${data.active_count} jugadores activos`}
            {showInactive && inactiveCount > 0 && ` · ${inactiveCount} de baja`}
          </p>
          {closesOn && (
            <p
              id={closingId}
              className="mt-1 flex items-start gap-1.5 text-sm text-muted-foreground"
            >
              <CalendarClock className="mt-0.5 size-4 shrink-0" aria-hidden />
              <span>
                {data.roster_closed
                  ? `Las altas cerraron el ${formatDayMonth(closesOn)}, cuando empezaron los playoffs.`
                  : `Las altas cierran el ${formatDayMonth(closesOn)}, cuando empiezan los playoffs.`}
                {data.roster_closed &&
                  canManage &&
                  " Las bajas siguen abiertas."}
              </span>
            </p>
          )}
        </div>
        {canManage && (
          <AddPlayers
            roster={roster}
            teamName={team.name}
            activePersonIds={activePersonIds}
            closedNoteId={data.roster_closed ? closingId : undefined}
          />
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
        <div className="flex items-center gap-2">
          <Checkbox
            id={toggleId}
            checked={showInactive}
            onCheckedChange={(value) => setShowInactive(value === true)}
          />
          <Label htmlFor={toggleId} className="font-normal">
            Mostrar también los de baja
          </Label>
        </div>
        {!canManage && (
          <p className="text-sm text-muted-foreground">
            Lo gestionan el administrador y los delegados de {team.name}.
          </p>
        )}
      </div>

      {needsConsent > 0 && (
        <p className="text-sm text-muted-foreground">
          {needsConsent === 1
            ? "1 menor no tiene"
            : `${needsConsent} menores no tienen`}{" "}
          registrado el consentimiento de su padre, madre o tutor.
          {canOpenPeople && " Se registra desde la ficha de cada persona."}
        </p>
      )}

      {entries.length === 0 ? (
        <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed px-4 py-16 text-center">
          <Users className="size-8 text-muted-foreground" aria-hidden />
          <p className="font-semibold">
            {showInactive
              ? "El plantel todavía no tiene jugadores"
              : "No hay jugadores activos"}
          </p>
          <p className="max-w-sm text-sm text-muted-foreground">
            {canManage && !data.roster_closed
              ? "Dalos de alta eligiendo jugadores de la organización o cargando personas nuevas."
              : `Todavía no dieron de alta jugadores en ${team.name}.`}
          </p>
        </div>
      ) : (
        <DataTable columns={columns} data={entries} pageSize={25} />
      )}
    </section>
  )
}

export default RosterView
