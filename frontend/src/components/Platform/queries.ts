import { keepPreviousData, queryOptions } from "@tanstack/react-query"

import { PlatformService } from "@/client"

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
