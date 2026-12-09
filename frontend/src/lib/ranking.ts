import { queryOptions } from "@tanstack/react-query"

import {
  type CategoryGender,
  type RankingCategoryPublic,
  RankingService,
} from "@/client"

export const rankingCategoriesKey = ["rankingCategories"]

/** El catálogo de categorías de ranking de la plataforma (ADR 0014). */
export const rankingCategoriesQueryOptions = () =>
  queryOptions({
    queryKey: rankingCategoriesKey,
    queryFn: async () =>
      (await RankingService.readRankingCategories()).data.data,
    staleTime: 5 * 60_000,
  })

/** La rama de una categoría de ranking: solo masculina o femenina. */
export const RANKING_GENDERS = [
  "male",
  "female",
] as const satisfies readonly CategoryGender[]

const GENDER_WORDS: Record<CategoryGender, string> = {
  male: "masculino",
  female: "femenino",
  mixed: "mixto",
}

/** "Maxi +35 masculino". */
export const rankingCategoryLabel = (
  category: Pick<RankingCategoryPublic, "name" | "gender">,
) => `${category.name} ${GENDER_WORDS[category.gender]}`
