import { keepPreviousData, queryOptions } from "@tanstack/react-query"

import { OrganizationsService, PlatformService } from "@/client"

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

/**
 * Todas las personas y organizaciones, para mostrar a quién y de dónde es cada pedido de
 * corrección (el pedido solo trae los ids).
 */
export const allPeopleQueryOptions = () => platformPeopleQueryOptions("", 10000)

export const allOrganizationsQueryOptions = () =>
  queryOptions({
    queryKey: ["organizations", "all"],
    queryFn: async () =>
      (
        await OrganizationsService.readOrganizations({
          query: { limit: 10000 },
        })
      ).data,
  })
