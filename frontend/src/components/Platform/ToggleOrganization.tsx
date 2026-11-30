import { useMutation, useQueryClient } from "@tanstack/react-query"
import { useState } from "react"

import { type OrganizationPublic, OrganizationsService } from "@/client"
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

interface ToggleOrganizationProps {
  organization: OrganizationPublic
}

/** Activa una organización, o la desactiva después de confirmar. */
const ToggleOrganization = ({ organization }: ToggleOrganizationProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const activate = !organization.is_active

  const mutation = useMutation({
    mutationFn: () =>
      OrganizationsService.updateOrganizationPlatform({
        path: { organization_id: organization.id },
        body: { is_active: activate },
      }),
    onSuccess: () => {
      showSuccessToast(
        `${organization.name} quedó ${activate ? "activa" : "desactivada"}`,
      )
      setIsOpen(false)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["organizations"] })
      queryClient.invalidateQueries({ queryKey: ["myOrganizations"] })
      queryClient.invalidateQueries({
        queryKey: ["organization", organization.slug],
      })
    },
  })

  if (activate) {
    return (
      <LoadingButton
        variant="outline"
        size="sm"
        loading={mutation.isPending}
        onClick={() => mutation.mutate()}
        aria-label={`Activar ${organization.name}`}
      >
        Activar
      </LoadingButton>
    )
  }

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DialogTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          aria-label={`Desactivar ${organization.name}`}
        >
          Desactivar
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Desactivar organización</DialogTitle>
          <DialogDescription>
            Los miembros de <strong>{organization.name}</strong> van a dejar de
            poder entrar. No se borra nada y la podés volver a activar.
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
            Desactivar
          </LoadingButton>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

export default ToggleOrganization
