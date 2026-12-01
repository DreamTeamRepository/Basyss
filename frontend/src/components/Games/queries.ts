import { queryOptions } from "@tanstack/react-query"

import { GamesService } from "@/client"
import { stagesKey } from "@/components/Formats/queries"

export interface TournamentGamesFilters {
  groupId?: string
  dateFrom?: string
  dateTo?: string
}

/** Los partidos del torneo por día. Cuelgan de las fases: programar un partido o
 * cambiar el formato los refresca junto con el fixture. */
export const tournamentGamesQueryOptions = (
  slug: string,
  tournamentId: string,
  filters: TournamentGamesFilters,
) =>
  queryOptions({
    queryKey: [...stagesKey(slug, tournamentId), "games", filters],
    queryFn: async () =>
      (
        await GamesService.readTournamentGames({
          path: { org_slug: slug, tournament_id: tournamentId },
          query: {
            group_id: filters.groupId || null,
            date_from: filters.dateFrom || null,
            date_to: filters.dateTo || null,
          },
        })
      ).data,
  })

/** Los partidos del usuario actual como árbitro o planillero. */
export const myGamesQueryOptions = (slug: string) =>
  queryOptions({
    queryKey: ["organization", slug, "games", "mine"],
    queryFn: async () =>
      (await GamesService.readMyGames({ path: { org_slug: slug } })).data,
  })
