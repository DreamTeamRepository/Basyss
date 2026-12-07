import { queryOptions, useQuery } from "@tanstack/react-query"

import { type StandingsPublic, StandingsService } from "@/client"
import { stagesKey } from "@/components/Formats/queries"
import TeamCrest from "@/components/Public/TeamCrest"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"

/** La tabla de un cuadro. Cuelga de las fases: cargar un resultado la refresca junto
 * con el fixture. */
export const standingsQueryOptions = (
  slug: string,
  tournamentId: string,
  groupId: string,
) =>
  queryOptions({
    queryKey: [...stagesKey(slug, tournamentId), "standings", groupId],
    queryFn: async () =>
      (
        await StandingsService.readStandings({
          path: {
            org_slug: slug,
            tournament_id: tournamentId,
            group_id: groupId,
          },
        })
      ).data,
  })

const COLUMNS: Array<[string, string]> = [
  ["PJ", "Partidos jugados"],
  ["PG", "Ganados"],
  ["PP", "Perdidos"],
  ["TF", "Tantos a favor"],
  ["TC", "Tantos en contra"],
  ["Dif", "Diferencia"],
  ["Pts", "Puntos"],
]

/** Tabla de posiciones de un cuadro todos contra todos, con el criterio del Apéndice D
 * de FIBA que definió cada posición empatada en puntos. */
const StandingsTable = ({
  orgSlug,
  tournamentId,
  groupId,
  groupName,
}: {
  orgSlug: string
  tournamentId: string
  groupId: string
  groupName: string
}) => {
  const { data, isPending } = useQuery(
    standingsQueryOptions(orgSlug, tournamentId, groupId),
  )
  if (isPending) return <Skeleton className="h-40 w-full" />
  if (!data) return null
  return <StandingsView data={data} groupName={groupName} />
}

/** La tabla ya cargada: la usan la administración y las páginas públicas. */
export const StandingsView = ({
  data,
  groupName,
}: {
  data: StandingsPublic
  groupName: string
}) => {
  return (
    <section
      aria-label={`Tabla de ${groupName}`}
      className="flex flex-col gap-2"
    >
      <h4 className="type-label text-muted-foreground">Tabla de posiciones</h4>
      <div className="overflow-x-auto rounded-lg border bg-card">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-10 text-right">
                <abbr title="Posición">#</abbr>
              </TableHead>
              <TableHead>Equipo</TableHead>
              {COLUMNS.map(([short, title]) => (
                <TableHead key={short} className="text-right">
                  <abbr title={title} className="no-underline">
                    {short}
                  </abbr>
                </TableHead>
              ))}
              <TableHead>Desempate</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.rows.map((row) => (
              <TableRow key={row.slot_id}>
                <TableCell className="text-right tabular">
                  {row.position}
                </TableCell>
                <TableCell className="max-w-56 font-medium" title={row.label}>
                  <span className="flex items-center gap-2">
                    {row.team && (
                      <TeamCrest
                        name={row.team.name}
                        shortName={row.team.short_name}
                        brand={row.team.brand}
                        size="sm"
                      />
                    )}
                    <span className="min-w-0 truncate">{row.label}</span>
                  </span>
                </TableCell>
                {[
                  row.played,
                  row.won,
                  row.lost,
                  row.points_for,
                  row.points_against,
                  row.diff > 0 ? `+${row.diff}` : row.diff,
                  row.points,
                ].map((value, index) => (
                  <TableCell
                    key={COLUMNS[index][0]}
                    className={
                      index === COLUMNS.length - 1
                        ? "text-right font-semibold tabular"
                        : "text-right tabular"
                    }
                  >
                    {value}
                  </TableCell>
                ))}
                <TableCell className="text-xs text-muted-foreground">
                  {row.criterion === "points" ? "" : row.criterion_name}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
    </section>
  )
}

export default StandingsTable
