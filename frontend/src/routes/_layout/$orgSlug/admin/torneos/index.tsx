import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, useNavigate } from "@tanstack/react-router"
import { Trophy } from "lucide-react"
import { useMemo } from "react"

import { DataTable } from "@/components/Common/DataTable"
import { seasonsQueryOptions } from "@/components/Competition/queries"
import { PendingRows } from "@/components/People/PageStates"
import { getTournamentColumns } from "@/components/Tournaments/columns"
import { tournamentsQueryOptions } from "@/components/Tournaments/queries"
import TournamentDialog from "@/components/Tournaments/TournamentDialog"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import useAuth from "@/hooks/useAuth"
import { organizationQueryOptions } from "@/hooks/useOrganizations"
import { canManageOrganization } from "@/lib/roles"

type TournamentsSearch = { temporada?: string }

const ALL = "all"

export const Route = createFileRoute("/_layout/$orgSlug/admin/torneos/")({
  component: Tournaments,
  validateSearch: (search: Record<string, unknown>): TournamentsSearch => ({
    temporada:
      typeof search.temporada === "string" && search.temporada
        ? search.temporada
        : undefined,
  }),
  head: () => ({
    meta: [
      {
        title: "Torneos · BasquetApp",
      },
    ],
  }),
})

function Tournaments() {
  const { orgSlug } = Route.useParams()
  const { temporada: seasonId } = Route.useSearch()
  const navigate = useNavigate({ from: Route.fullPath })
  const { user } = useAuth()
  // El layout de la organización ya la cargó.
  const { data: organization } = useSuspenseQuery(
    organizationQueryOptions(orgSlug),
  )
  // Los ve cualquier miembro; los gestiona el administrador.
  const canManage = canManageOrganization(organization.roles, user)
  const { data: seasons } = useQuery(seasonsQueryOptions(orgSlug))
  const seasonList = seasons?.data ?? []

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Torneos</h1>
          <p className="text-muted-foreground">
            Las competencias de {organization.name}, cada una con su reglamento
          </p>
        </div>
        {canManage && (
          <TournamentDialog orgSlug={orgSlug} defaultSeasonId={seasonId} />
        )}
      </div>

      {(seasonList.length > 1 || seasonId) && (
        <Select
          value={seasonId ?? ALL}
          onValueChange={(value) =>
            navigate({
              search: { temporada: value === ALL ? undefined : value },
              replace: true,
            })
          }
        >
          <SelectTrigger
            className="w-full sm:w-56"
            aria-label="Filtrar por temporada"
          >
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            <SelectItem value={ALL}>Todas las temporadas</SelectItem>
            {seasonList.map((season) => (
              <SelectItem key={season.id} value={season.id}>
                Temporada {season.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}

      <TournamentsTable
        orgSlug={orgSlug}
        seasonId={seasonId}
        canManage={canManage}
      />
    </div>
  )
}

function TournamentsTable({
  orgSlug,
  seasonId,
  canManage,
}: {
  orgSlug: string
  seasonId?: string
  canManage: boolean
}) {
  const { data, isPending } = useQuery(
    tournamentsQueryOptions(orgSlug, seasonId),
  )
  const columns = useMemo(() => getTournamentColumns(orgSlug), [orgSlug])

  if (isPending) return <PendingRows />

  const tournaments = data?.data ?? []
  if (tournaments.length === 0) {
    return (
      <div className="flex flex-col items-center gap-3 rounded-lg border border-dashed py-16 text-center">
        <Trophy className="size-8 text-muted-foreground" aria-hidden />
        <p className="font-semibold">
          {seasonId
            ? "No hay torneos en esta temporada"
            : "Todavía no hay torneos"}
        </p>
        <p className="max-w-sm text-sm text-muted-foreground">
          {canManage
            ? "Creá un torneo eligiendo su temporada y su categoría. Arranca con el reglamento FIBA."
            : "El administrador de la organización todavía no creó torneos."}
        </p>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm text-muted-foreground" aria-live="polite">
        {tournaments.length === 1
          ? "1 torneo"
          : `${tournaments.length} torneos`}
      </p>
      <DataTable columns={columns} data={tournaments} />
    </div>
  )
}
