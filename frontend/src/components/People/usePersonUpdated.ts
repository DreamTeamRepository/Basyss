import { useQueryClient } from "@tanstack/react-query"

import type { OrgPersonPublic } from "@/client"
import { peopleKey, personQueryOptions } from "./queries"

/** Después de cambiar una persona: la ficha queda al día y la lista se vuelve a pedir. */
export const usePersonUpdated = (orgSlug: string) => {
  const queryClient = useQueryClient()
  return (person: OrgPersonPublic) => {
    queryClient.setQueryData(
      personQueryOptions(orgSlug, person.person_id).queryKey,
      person,
    )
    queryClient.invalidateQueries({
      queryKey: [...peopleKey(orgSlug), "list"],
    })
  }
}

export default usePersonUpdated
