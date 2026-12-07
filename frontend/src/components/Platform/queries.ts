import { keepPreviousData, queryOptions } from "@tanstack/react-query"

import { type Feature, PlansService, PlatformService } from "@/client"

export const platformPeopleKey = ["platformPeople"]

export const platformPeopleQueryOptions = (q: string, limit = 100) =>
  queryOptions({
    queryKey: [...platformPeopleKey, { q, limit }],
    queryFn: async () =>
      (
        await PlatformService.searchPeople({
          query: { q: q || null, limit },
        })
      ).data,
    placeholderData: keepPreviousData,
  })

export const correctionsKey = ["corrections"]

export const correctionsQueryOptions = (pendingOnly: boolean) =>
  queryOptions({
    queryKey: [...correctionsKey, { pendingOnly }],
    queryFn: async () =>
      (
        await PlatformService.readCorrections({
          query: { pending_only: pendingOnly },
        })
      ).data,
  })

export const plansKey = ["plans"]

export const plansQueryOptions = () =>
  queryOptions({
    queryKey: plansKey,
    queryFn: async () => (await PlansService.readPlans()).data,
  })

/** Cómo se llama cada función en la pantalla (E10.5). */
export const FEATURE_LABELS: Record<Feature, string> = {
  public_site: "Páginas públicas",
  player_stats: "Estadísticas por jugador",
  live: "Mesa en vivo",
  advanced_stats: "Estadísticas avanzadas",
  sponsor: "Sponsor del torneo",
}
