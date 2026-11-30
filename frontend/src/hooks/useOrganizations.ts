import { queryOptions, useQuery } from "@tanstack/react-query"
import { useParams } from "@tanstack/react-router"
import { AxiosError } from "axios"

import { OrgsService, UsersService } from "@/client"
import { isLoggedIn } from "./useAuth"

export const myOrganizationsQueryOptions = () =>
  queryOptions({
    queryKey: ["myOrganizations"],
    queryFn: async () => (await UsersService.readMyOrganizations()).data,
    enabled: isLoggedIn(),
  })

export const organizationQueryOptions = (slug: string) =>
  queryOptions({
    queryKey: ["organization", slug],
    queryFn: async () =>
      (await OrgsService.readOrganization({ path: { org_slug: slug } })).data,
    // Un 404 no se arregla reintentando: no existe o no sos miembro.
    retry: (failureCount, error) => !isNotFound(error) && failureCount < 3,
  })

export const isNotFound = (error: unknown) =>
  error instanceof AxiosError && error.response?.status === 404

/** La organización de la ruta actual, si la ruta está dentro de una. */
export const useCurrentOrganization = () => {
  const { orgSlug } = useParams({ strict: false })
  const query = useQuery({
    ...organizationQueryOptions(orgSlug ?? ""),
    enabled: Boolean(orgSlug),
  })
  return { orgSlug, organization: orgSlug ? query.data : undefined, query }
}
