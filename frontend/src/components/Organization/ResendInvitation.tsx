import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Loader2, Send } from "lucide-react"
import { useState } from "react"

import {
  type InvitationCreated,
  type InvitationPublic,
  OrgsService,
} from "@/client"
import { InvitationLink } from "@/components/Common/InvitationLink"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

interface ResendInvitationProps {
  orgSlug: string
  invitation: InvitationPublic
}

/**
 * Vuelve a mandar una invitación pendiente o vencida (de miembro, de delegado de un
 * equipo o de reclamo): renueva el vencimiento y el link, y el anterior deja de servir.
 * Sin email configurado, muestra el link nuevo para copiarlo.
 */
const ResendInvitation = ({ orgSlug, invitation }: ResendInvitationProps) => {
  const [resent, setResent] = useState<InvitationCreated | null>(null)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: async () =>
      (
        await OrgsService.resendInvitation({
          path: { org_slug: orgSlug, invitation_id: invitation.id },
        })
      ).data,
    onSuccess: (data) => {
      if (data.link) {
        setResent(data)
        return
      }
      showSuccessToast(`Reenviamos la invitación a ${data.email}`)
    },
    // Por ejemplo, el 409 si la aceptaron mientras tanto.
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({
        queryKey: ["organization", orgSlug, "invitations"],
      })
    },
  })

  return (
    <>
      <Button
        variant="ghost"
        size="sm"
        aria-label={`Reenviar la invitación a ${invitation.email}`}
        disabled={mutation.isPending}
        onClick={() => mutation.mutate()}
      >
        {mutation.isPending ? (
          <Loader2 className="animate-spin" aria-hidden />
        ) : (
          <Send aria-hidden />
        )}
        Reenviar
      </Button>
      <Dialog
        open={resent !== null}
        onOpenChange={(open) => {
          if (!open) setResent(null)
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Link nuevo</DialogTitle>
            <DialogDescription>
              El link anterior ya no sirve: mandale este.
            </DialogDescription>
          </DialogHeader>
          {resent?.link && (
            <InvitationLink
              link={resent.link}
              email={resent.email}
              expiresAt={resent.expires_at}
            />
          )}
          <DialogFooter>
            <DialogClose asChild>
              <Button>Listo</Button>
            </DialogClose>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}

export default ResendInvitation
