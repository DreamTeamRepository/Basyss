import { useMutation, useQueryClient } from "@tanstack/react-query"
import { UserMinus } from "lucide-react"
import { useState } from "react"

import { type RegistrationPublic, RegistrationsService } from "@/client"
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
import { handleError } from "@/utils"
import { teamsKey } from "./queries"

interface RemoveRegistrationProps {
  orgSlug: string
  tournamentName: string
  registration: RegistrationPublic
}

/** Dar de baja la inscripción de un equipo en el torneo, con confirmación. */
const RemoveRegistration = ({
  orgSlug,
  tournamentName,
  registration,
}: RemoveRegistrationProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const { team } = registration

  const mutation = useMutation({
    mutationFn: () =>
      RegistrationsService.deleteRegistration({
        path: {
          org_slug: orgSlug,
          tournament_id: registration.tournament_id,
          registration_id: registration.id,
        },
      }),
    onSuccess: () => {
      showSuccessToast(`Diste de baja a ${team.name} de ${tournamentName}`)
      setIsOpen(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      // Las inscripciones cuelgan de la clave de los equipos.
      queryClient.invalidateQueries({ queryKey: teamsKey(orgSlug) })
    },
  })

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DialogTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          aria-label={`Dar de baja a ${team.name}`}
        >
          <UserMinus aria-hidden />
          <span className="hidden lg:inline">Dar de baja</span>
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Dar de baja</DialogTitle>
          <DialogDescription>
            ¿Dar de baja a <strong>{team.name}</strong> de {tournamentName}? El
            equipo sigue en la organización y se puede volver a inscribir, pero
            su plantel en este torneo se borra.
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
            Dar de baja
          </LoadingButton>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export default RemoveRegistration
