import { queryOptions } from "@tanstack/react-query"

import { HomeService } from "@/client"

/** El Inicio de la organización. Cuelga de la organización: lo que la refresca, lo
 * refresca también. */
export const homeKey = (slug: string) => ["organization", slug, "home"]

export const homeQueryOptions = (slug: string) =>
  queryOptions({
    queryKey: homeKey(slug),
    queryFn: async () =>
      (await HomeService.readHome({ path: { org_slug: slug } })).data,
    // Con partidos en juego, el marcador se mantiene al día.
    refetchInterval: (query) =>
      query.state.data?.live.length ? 30_000 : false,
  })

export const searchQueryOptions = (slug: string, q: string) =>
  queryOptions({
    queryKey: ["organization", slug, "search", q],
    queryFn: async () =>
      (await HomeService.search({ path: { org_slug: slug }, query: { q } }))
        .data,
    enabled: q.length >= 2,
    staleTime: 30_000,
  })
