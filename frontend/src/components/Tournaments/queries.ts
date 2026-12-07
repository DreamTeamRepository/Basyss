import { queryOptions } from "@tanstack/react-query"

import { type SponsorPublic, TournamentsService } from "@/client"
import { isNotFound } from "@/hooks/useOrganizations"

/** La clave de todo lo de torneos de una organización, para invalidar. */
export const tournamentsKey = (slug: string) => [
  "organization",
  slug,
  "tournaments",
]

export const tournamentsQueryOptions = (slug: string, seasonId?: string) =>
  queryOptions({
    queryKey: [...tournamentsKey(slug), "list", seasonId ?? "all"],
    queryFn: async () =>
      (
        await TournamentsService.readTournaments({
          path: { org_slug: slug },
          query: seasonId ? { season_id: seasonId } : undefined,
        })
      ).data,
  })

export const tournamentKey = (slug: string, tournamentId: string) => [
  ...tournamentsKey(slug),
  "detail",
  tournamentId,
]

export const tournamentQueryOptions = (slug: string, tournamentId: string) =>
  queryOptions({
    queryKey: tournamentKey(slug, tournamentId),
    queryFn: async () =>
      (
        await TournamentsService.readTournament({
          path: { org_slug: slug, tournament_id: tournamentId },
        })
      ).data,
    retry: (failureCount, error) => !isNotFound(error) && failureCount < 3,
  })

export const sponsorKey = (slug: string, tournamentId: string) => [
  ...tournamentKey(slug, tournamentId),
  "sponsor",
]

/** El cliente generado convierte un null de la API en `{}`: sin nombre, no hay sponsor. */
export const sponsorOrNull = (
  sponsor: SponsorPublic | null | undefined,
): SponsorPublic | null => (sponsor?.name ? sponsor : null)

/** El sponsor del torneo (E11.3), o null si no tiene. */
export const sponsorQueryOptions = (slug: string, tournamentId: string) =>
  queryOptions({
    queryKey: sponsorKey(slug, tournamentId),
    queryFn: async () =>
      sponsorOrNull(
        (
          await TournamentsService.readSponsor({
            path: { org_slug: slug, tournament_id: tournamentId },
          })
        ).data,
      ),
  })
