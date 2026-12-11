import { queryOptions } from "@tanstack/react-query"

import { PublicService, RankingService, type RankingZone } from "@/client"
import { isNotFound } from "@/hooks/useOrganizations"

/** Lo público de cada organización (E4.6 y E6.6): no necesita iniciar sesión. */
export const publicKey = (slug: string) => ["public", slug]

const retry = (failureCount: number, error: unknown) =>
  !isNotFound(error) && failureCount < 3

export const publicOrganizationQueryOptions = (slug: string) =>
  queryOptions({
    queryKey: publicKey(slug),
    queryFn: async () =>
      (await PublicService.readPublicOrganization({ path: { org_slug: slug } }))
        .data,
    retry,
  })

export const publicTournamentQueryOptions = (
  slug: string,
  tournamentId: string,
) =>
  queryOptions({
    queryKey: [...publicKey(slug), tournamentId],
    queryFn: async () =>
      (
        await PublicService.readPublicTournament({
          path: { org_slug: slug, tournament_id: tournamentId },
        })
      ).data,
    retry,
  })

/** El perfil de carrera por el link propio (E13.2). */
export const publicProfileQueryOptions = (link: string) =>
  queryOptions({
    queryKey: ["public", "profiles", link],
    queryFn: async () =>
      (await PublicService.readPublicProfile({ path: { link } })).data,
    retry,
  })

export const STAT_LABELS: Record<string, string> = {
  points: "Puntos",
  rebounds: "Rebotes",
  assists: "Asistencias",
  steals: "Robos",
  blocks: "Tapas",
  efficiency: "Valoración",
}

/** El ranking de jugadores (E13.3): lo que hay para elegir, el ranking de una
 * categoría de ranking en una zona y los lugares de una persona. */
export const rankingOptionsQueryOptions = () =>
  queryOptions({
    queryKey: ["public", "rankings", "options"],
    queryFn: async () => (await RankingService.readPublicRankingOptions()).data,
  })

export const rankingQueryOptions = (
  rankingCategoryId: string,
  zone: RankingZone,
  code: string,
) =>
  queryOptions({
    queryKey: ["public", "rankings", rankingCategoryId, zone, code],
    queryFn: async () =>
      (
        await RankingService.readPublicRanking({
          query: { ranking_category_id: rankingCategoryId, zone, code },
        })
      ).data,
    retry,
  })

export const personRankingQueryOptions = (personId: string) =>
  queryOptions({
    queryKey: ["public", "rankings", "people", personId],
    queryFn: async () =>
      (
        await RankingService.readPublicPersonRanking({
          path: { person_id: personId },
        })
      ).data,
    retry,
  })
