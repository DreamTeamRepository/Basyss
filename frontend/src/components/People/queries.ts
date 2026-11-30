import { keepPreviousData, queryOptions } from "@tanstack/react-query"

import { PeopleService, type PersonRole } from "@/client"
import { isNotFound } from "@/hooks/useOrganizations"

/** La clave de todo lo de personas de una organización, para invalidar. */
export const peopleKey = (slug: string) => ["organization", slug, "people"]

export const peopleQueryOptions = (
  slug: string,
  filters: { role?: PersonRole; q?: string },
) =>
  queryOptions({
    queryKey: [...peopleKey(slug), "list", filters],
    queryFn: async () =>
      (
        await PeopleService.readPeople({
          path: { org_slug: slug },
          query: { role: filters.role ?? null, q: filters.q || null },
        })
      ).data,
    // Mientras escribe en la búsqueda, la tabla sigue mostrando lo anterior.
    placeholderData: keepPreviousData,
  })

export const personQueryOptions = (slug: string, personId: string) =>
  queryOptions({
    queryKey: [...peopleKey(slug), "detail", personId],
    queryFn: async () =>
      (
        await PeopleService.readPerson({
          path: { org_slug: slug, person_id: personId },
        })
      ).data,
    retry: (failureCount, error) => !isNotFound(error) && failureCount < 3,
  })
