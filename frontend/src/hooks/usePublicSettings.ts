import { queryOptions, useQuery } from "@tanstack/react-query"

import { UtilsService } from "@/client"

export const publicSettingsQueryOptions = () =>
  queryOptions({
    queryKey: ["publicSettings"],
    queryFn: async () => (await UtilsService.readPublicSettings()).data,
    // Cambia solo con un deploy
    staleTime: Number.POSITIVE_INFINITY,
  })

/** Si la app manda emails. Mientras no se sabe, `undefined`. */
export const useEmailsEnabled = () =>
  useQuery(publicSettingsQueryOptions()).data?.emails_enabled
