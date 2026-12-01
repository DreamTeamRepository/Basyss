import { queryOptions } from "@tanstack/react-query"

import { CategoriesService, SeasonsService } from "@/client"

/** La clave de las temporadas de una organización, para invalidar. */
export const seasonsKey = (slug: string) => ["organization", slug, "seasons"]

/** La clave de las categorías de una organización, para invalidar. */
export const categoriesKey = (slug: string) => [
  "organization",
  slug,
  "categories",
]

export const seasonsQueryOptions = (slug: string) =>
  queryOptions({
    queryKey: seasonsKey(slug),
    queryFn: async () =>
      (await SeasonsService.readSeasons({ path: { org_slug: slug } })).data,
  })

export const categoriesQueryOptions = (slug: string) =>
  queryOptions({
    queryKey: categoriesKey(slug),
    queryFn: async () =>
      (await CategoriesService.readCategories({ path: { org_slug: slug } }))
        .data,
  })
