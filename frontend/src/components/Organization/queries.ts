import { queryOptions } from "@tanstack/react-query"

import { OrgsService } from "@/client"

export const membersQueryOptions = (slug: string) =>
  queryOptions({
    queryKey: ["organization", slug, "members"],
    queryFn: async () =>
      (await OrgsService.readMembers({ path: { org_slug: slug } })).data,
  })

export const invitationsQueryOptions = (slug: string) =>
  queryOptions({
    queryKey: ["organization", slug, "invitations"],
    queryFn: async () =>
      (await OrgsService.readInvitations({ path: { org_slug: slug } })).data,
  })
