import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useNavigate } from "@tanstack/react-router"
import { UserMinus } from "lucide-react"
import { useState } from "react"

import { type OrgPersonPublic, PeopleService } from "@/client"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { fullName } from "@/lib/people"
import { handleError } from "@/utils"
import { peopleKey } from "./queries"

interface RemovePersonProps {
  orgSlug: string
  organizationName: string
  person: OrgPersonPublic
}

/** Quita a la persona de la organización. Sigue existiendo en la plataforma. */
const RemovePerson = ({
  orgSlug,
  organizationName,
  person,
}: RemovePersonProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const name = fullName(person)

  const mutation = useMutation({
    mutationFn: () =>
      PeopleService.deletePerson({
        path: { org_slug: orgSlug, person_id: person.person_id },
      }),
    onSuccess: async () => {
      showSuccessToast(`${name} ya no está en ${organizationName}`)
      setIsOpen(false)
      await navigate({ to: "/$orgSlug/admin/personas", params: { orgSlug } })
      queryClient.removeQueries({
        queryKey: [...peopleKey(orgSlug), "detail", person.person_id],
      })
      queryClient.invalidateQueries({ queryKey: peopleKey(orgSlug) })
    },
    onError: handleError.bind(showErrorToast),
  })

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DialogTrigger asChild>
        <Button variant="destructive" size="sm" className="w-fit">
          <UserMinus aria-hidden />
          Quitar de la organización
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Quitar de la organización</DialogTitle>
          <DialogDescription>
            ¿Quitar a <strong>{name}</strong> de {organizationName}? Se borran
            sus roles, su contacto y su consentimiento en la organización. La
            persona sigue existiendo en la plataforma.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter className="mt-4">
          <DialogClose asChild>
            <Button variant="outline" disabled={mutation.isPending}>
              Cancelar
            </Button>
          </DialogClose>
          <LoadingButton
            variant="destructive"
            loading={mutation.isPending}
            onClick={() => mutation.mutate()}
          >
            Quitar
          </LoadingButton>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export default RemovePerson
