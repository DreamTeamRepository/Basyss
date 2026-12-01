import { queryOptions } from "@tanstack/react-query"

import { VenuesService } from "@/client"

/** La clave de todo lo de sedes de una organización, para invalidar. */
export const venuesKey = (slug: string) => ["organization", slug, "venues"]

export const venuesQueryOptions = (slug: string) =>
  queryOptions({
    queryKey: [...venuesKey(slug), "list"],
    queryFn: async () =>
      (await VenuesService.readVenues({ path: { org_slug: slug } })).data,
  })
