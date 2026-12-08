import { queryOptions } from "@tanstack/react-query"
import { Link } from "@tanstack/react-router"

import {
  type PublicRoundAwards,
  PublicService,
  type SponsorPublic,
} from "@/client"
import { RoundAwardsPlacaButton } from "@/components/Placas/RoundAwardsPlaca"
import { cn } from "@/lib/utils"
import { publicKey } from "./queries"
import TeamCrest from "./TeamCrest"

/** El MVP y el equipo ideal de cada fecha (o ronda) completa del torneo (E12.3). Solo
 * vienen las fechas con todos sus partidos terminados. */
export const roundAwardsQueryOptions = (slug: string, tournamentId: string) =>
  queryOptions({
    queryKey: [...publicKey(slug), tournamentId, "round-awards"],
    queryFn: async () =>
      (
        await PublicService.readPublicRoundAwards({
          path: { org_slug: slug, tournament_id: tournamentId },
        })
      ).data,
  })

/** "de la fecha" en todos contra todos, "de la ronda" en eliminación. */
export const roundWord = (awards: Pick<PublicRoundAwards, "group_format">) =>
  awards.group_format === "knockout" ? "de la ronda" : "de la fecha"

/** El equipo ideal de una fecha, del primero (el MVP de la fecha) al quinto, con la
 * valoración de su mejor partido de la fecha. Va al pie de la fecha en el torneo. Con
 * `placa`, el botón de la placa de la fecha (E12.5) en el encabezado. */
export function RoundAwardsPanel({
  awards,
  orgSlug,
  tournamentId,
  placa,
  className,
}: {
  awards: PublicRoundAwards
  orgSlug: string
  tournamentId: string
  placa?: {
    tournamentName: string
    sponsor: SponsorPublic | null | undefined
  }
  className?: string
}) {
  const word = roundWord(awards)
  return (
    <section
      aria-label={`Premios de ${awards.round_name}`}
      className={cn("flex flex-col gap-1.5 px-3 py-2", className)}
    >
      <div className="flex min-h-9 items-center justify-between gap-2">
        <h4 className="text-sm font-medium">Equipo ideal {word}</h4>
        {placa && (
          <RoundAwardsPlacaButton
            tournamentName={placa.tournamentName}
            awards={awards}
            sponsor={placa.sponsor}
            className="h-8 px-2 text-xs"
          />
        )}
      </div>
      <ol aria-label={`Equipo ideal ${word}`} className="flex flex-col">
        {awards.ideal_team.map((player) => {
          const mvp = player.position === 1
          return (
            <li
              key={player.person_id}
              className="flex items-center justify-between gap-3 py-1 text-sm"
            >
              <span className="flex min-w-0 flex-1 items-center gap-1.5">
                <span className="w-4 shrink-0 text-right text-muted-foreground tabular">
                  {player.position}
                </span>
                <TeamCrest
                  name={player.team_name}
                  shortName={player.team_short_name}
                  brand={player.team_brand}
                  size="sm"
                />
                <span className="min-w-0 truncate">
                  <Link
                    to="/$orgSlug/torneos/$tournamentId/jugadores/$personId"
                    params={{
                      orgSlug,
                      tournamentId,
                      personId: player.person_id,
                    }}
                    className={cn("hover:underline", mvp && "font-semibold")}
                  >
                    {player.name}
                  </Link>{" "}
                  <span className="text-muted-foreground">
                    {player.team_short_name ?? player.team_name}
                  </span>
                </span>
                {mvp && (
                  <span className="shrink-0 rounded-sm bg-primary px-1.5 text-xs font-semibold text-primary-foreground">
                    MVP {word}
                  </span>
                )}
              </span>
              <span className="shrink-0 tabular">
                {player.line.efficiency}{" "}
                <span className="text-xs text-muted-foreground">val.</span>
              </span>
            </li>
          )
        })}
      </ol>
    </section>
  )
}
