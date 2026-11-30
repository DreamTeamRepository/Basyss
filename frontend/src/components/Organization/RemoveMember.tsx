import { useMutation, useQueryClient } from "@tanstack/react-query"
import { UserMinus } from "lucide-react"
import { useState } from "react"

import { type MemberPublic, OrgsService } from "@/client"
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
import { roleLabel } from "@/lib/roles"
import { handleError } from "@/utils"

interface RemoveMemberProps {
  orgSlug: string
  member: MemberPublic
}

const RemoveMember = ({ orgSlug, member }: RemoveMemberProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const name = member.full_name || member.email
  const role = roleLabel(member.role)

  const mutation = useMutation({
    mutationFn: () =>
      OrgsService.deleteMember({
        path: { org_slug: orgSlug, membership_id: member.membership_id },
      }),
    onSuccess: () => {
      showSuccessToast(`${name} ya no es ${role}`)
      setIsOpen(false)
    },
    // Por ejemplo, el 409 de quitar al último administrador.
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      // Incluye la organización: si te quitaste a vos, cambian tus roles.
      queryClient.invalidateQueries({ queryKey: ["organization", orgSlug] })
      queryClient.invalidateQueries({ queryKey: ["myOrganizations"] })
    },
  })

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DialogTrigger asChild>
        <Button variant="ghost" size="sm" aria-label={`Quitar a ${name}`}>
          <UserMinus />
          Quitar
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Quitar miembro</DialogTitle>
          <DialogDescription>
            ¿Quitar a <strong>{name}</strong> como {role}? Va a dejar de tener
            ese rol en la organización.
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

export default RemoveMember
