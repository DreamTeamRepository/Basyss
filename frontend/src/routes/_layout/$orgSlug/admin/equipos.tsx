import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { Shield } from "lucide-react"
import { useMemo } from "react"

import { DataTable } from "@/components/Common/DataTable"
import { PendingRows } from "@/components/People/PageStates"
import { getTeamColumns } from "@/components/Teams/columns"
import {
  myTeamsQueryOptions,
  teamsQueryOptions,
} from "@/components/Teams/queries"
import TeamDialog from "@/components/Teams/TeamDialog"
import useAuth from "@/hooks/useAuth"
import { organizationQueryOptions } from "@/hooks/useOrganizations"
import { canManageOrganization } from "@/lib/roles"

export const Route = createFileRoute("/_layout/$orgSlug/admin/equipos")({
  component: Teams,
  head: () => ({
    meta: [
      {
        title: "Equipos · Basyss",
      },
    ],
  }),
})

function Teams() {
  const { orgSlug } = Route.useParams()
  const { user } = useAuth()
  // El layout de la organización ya la cargó.
  const { data: organization } = useSuspenseQuery(
    organizationQueryOptions(orgSlug),
  )
  // Los ve cualquier miembro; los gestiona el administrador.
  const canManage = canManageOrganization(organization.roles, user)

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Equipos</h1>
          <p className="text-muted-foreground">
            Los equipos de {organization.name} y sus delegados
          </p>
        </div>
        {canManage && <TeamDialog orgSlug={orgSlug} />}
      </div>

      <TeamsTable
        orgSlug={orgSlug}
        canManage={canManage}
        isDelegate={organization.roles.includes("delegate")}
      />
    </div>
  )
}

function TeamsTable({
  orgSlug,
  canManage,
  isDelegate,
}: {
  orgSlug: string
  canManage: boolean
  isDelegate: boolean
}) {
  const { data, isPending } = useQuery(teamsQueryOptions(orgSlug))
  // El delegado cambia el escudo de sus equipos (E11.2).
  const { data: mine } = useQuery({
    ...myTeamsQueryOptions(orgSlug),
    enabled: isDelegate && !canManage,
  })
  const columns = useMemo(
    () =>
      getTeamColumns(
        orgSlug,
        canManage,
        new Set((mine?.data ?? []).map((team) => team.id)),
      ),
    [orgSlug, canManage, mine],
  )

  if (isPending) return <PendingRows />

  const teams = data?.data ?? []
  if (teams.length === 0) {
    return (
      <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed py-16 text-center">
        <Shield className="size-8 text-muted-foreground" aria-hidden />
        <p className="font-semibold">Todavía no hay equipos</p>
        <p className="max-w-sm text-sm text-muted-foreground">
          {canManage
            ? "Cargá los equipos de la organización para inscribirlos en los torneos."
            : "El administrador de la organización todavía no cargó los equipos."}
        </p>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm text-muted-foreground" aria-live="polite">
        {teams.length === 1 ? "1 equipo" : `${teams.length} equipos`}
      </p>
      <DataTable columns={columns} data={teams} />
    </div>
  )
}
