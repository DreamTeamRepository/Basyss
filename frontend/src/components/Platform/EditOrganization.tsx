import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Pencil } from "lucide-react"
import { useState } from "react"

import { type OrganizationPublic, OrganizationsService } from "@/client"
import {
  type CityValue,
  LocalityPicker,
} from "@/components/Common/LocalityPicker"
import { httpStatus } from "@/components/People/errors"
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
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { extractErrorMessage, handleError } from "@/utils"

const cityOf = (organization: OrganizationPublic): CityValue => ({
  province_code: organization.province_code ?? null,
  city_code: organization.city_code ?? null,
})

/** El nombre y la ciudad de una organización (administrador de la plataforma). */
const EditOrganization = ({
  organization,
}: {
  organization: OrganizationPublic
}) => {
  const [isOpen, setIsOpen] = useState(false)
  const [name, setName] = useState(organization.name)
  const [city, setCity] = useState<CityValue>(cityOf(organization))
  const [cityError, setCityError] = useState<string>()
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const mutation = useMutation({
    mutationFn: () =>
      OrganizationsService.updateOrganizationPlatform({
        path: { organization_id: organization.id },
        body: { name: name.trim(), ...city },
      }),
    onSuccess: () => {
      showSuccessToast(`Guardaste ${name.trim()}`)
      setIsOpen(false)
    },
    onError: (error) => {
      if (httpStatus(error) === 422 && city.province_code) {
        setCityError(extractErrorMessage(error))
        return
      }
      handleError.call(showErrorToast, error)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["organizations"] })
      queryClient.invalidateQueries({ queryKey: ["myOrganizations"] })
      queryClient.invalidateQueries({
        queryKey: ["organization", organization.slug],
      })
      queryClient.invalidateQueries({ queryKey: ["public"] })
    },
  })

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    // Al abrir arranca con los datos actuales, aunque hayan cambiado.
    if (open) {
      setName(organization.name)
      setCity(cityOf(organization))
      setCityError(undefined)
    }
  }

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          aria-label={`Editar ${organization.name}`}
        >
          <Pencil aria-hidden />
          Editar
        </Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Editar organización</DialogTitle>
          <DialogDescription>
            El nombre y la ciudad de {organization.name}.
          </DialogDescription>
        </DialogHeader>
        <form
          noValidate
          className="grid gap-4 py-2"
          onSubmit={(event) => {
            event.preventDefault()
            if (city.province_code && !city.city_code) {
              setCityError("Elegí la ciudad o quitá la provincia")
              return
            }
            mutation.mutate()
          }}
        >
          <div className="flex flex-col gap-2">
            <Label htmlFor={`name-${organization.id}`}>Nombre</Label>
            <Input
              id={`name-${organization.id}`}
              value={name}
              onChange={(event) => setName(event.target.value)}
              maxLength={255}
              required
            />
          </div>
          <LocalityPicker
            value={city}
            onChange={(value) => {
              setCity(value)
              setCityError(undefined)
            }}
            cityName={organization.city_name}
            error={cityError}
          />
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline" disabled={mutation.isPending}>
                Cancelar
              </Button>
            </DialogClose>
            <LoadingButton
              type="submit"
              loading={mutation.isPending}
              disabled={!name.trim()}
            >
              Guardar
            </LoadingButton>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export default EditOrganization
