import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { MapPinPlus, Pencil } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { type VenueCreate, type VenuePublic, VenuesService } from "@/client"
import { httpStatus, validationField } from "@/components/People/errors"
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
import {
  Form,
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { extractErrorMessage, handleError } from "@/utils"
import { venuesKey } from "./queries"

const requiredText = (missing: string, max: number) =>
  z
    .string()
    .trim()
    .min(1, { message: missing })
    .max(max, { message: `Tiene que tener hasta ${max} caracteres` })

const formSchema = z.object({
  name: requiredText("Ingresá el nombre de la sede", 100),
  address: requiredText("Ingresá la calle y el número", 200),
  city: requiredText("Ingresá la localidad", 100),
  province: requiredText("Ingresá la provincia", 100),
  maps_url: z
    .string()
    .trim()
    .max(500, { message: "El link es demasiado largo" })
    .refine((value) => value === "" || /^https?:\/\//i.test(value), {
      message: "El link del mapa tiene que empezar con https://",
    }),
})

type FormData = z.infer<typeof formSchema>

const FIELDS = [
  "name",
  "address",
  "city",
  "province",
  "maps_url",
] as const satisfies readonly (keyof FormData)[]

const emptyValues: FormData = {
  name: "",
  address: "",
  city: "",
  province: "",
  maps_url: "",
}

const valuesOf = (venue?: VenuePublic): FormData =>
  venue
    ? {
        name: venue.name,
        address: venue.address,
        city: venue.city,
        province: venue.province,
        maps_url: venue.maps_url ?? "",
      }
    : emptyValues

const Required = () => (
  <>
    <span className="text-destructive" aria-hidden>
      *
    </span>
    <span className="sr-only">(obligatorio)</span>
  </>
)

interface VenueDialogProps {
  orgSlug: string
  /** Sin sede, el diálogo da de alta una nueva. */
  venue?: VenuePublic
}

/** Alta o edición de una sede, en un diálogo con su botón. */
const VenueDialog = ({ orgSlug, venue }: VenueDialogProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const isEdit = Boolean(venue)

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    // Valida al enviar: si los errores aparecen al salir de un campo, el formulario se
    // reacomoda y se pierde el clic que el usuario estaba haciendo.
    mode: "onSubmit",
    criteriaMode: "all",
    defaultValues: valuesOf(venue),
  })

  const mutation = useMutation({
    mutationFn: async (data: VenueCreate) =>
      venue
        ? (
            await VenuesService.updateVenue({
              path: { org_slug: orgSlug, venue_id: venue.id },
              body: data,
            })
          ).data
        : (
            await VenuesService.createVenue({
              path: { org_slug: orgSlug },
              body: data,
            })
          ).data,
    onSuccess: (saved) => {
      showSuccessToast(
        isEdit
          ? `Guardaste los cambios de ${saved.name}`
          : `Cargaste la sede ${saved.name}`,
      )
      form.reset(isEdit ? valuesOf(saved) : emptyValues)
      setIsOpen(false)
    },
    onError: (error) => {
      // 409: ya hay una sede con ese nombre. 422: un dato que el backend rechazó.
      const field =
        httpStatus(error) === 409 ? "name" : validationField(error, FIELDS)
      if (field) {
        form.setError(field, { message: extractErrorMessage(error) })
        return
      }
      handleError.call(showErrorToast, error)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: venuesKey(orgSlug) })
    },
  })

  const onSubmit = (data: FormData) => {
    mutation.mutate({
      name: data.name,
      address: data.address,
      city: data.city,
      province: data.province,
      maps_url: data.maps_url || null,
    })
  }

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (open) form.reset(valuesOf(venue))
  }

  const title = isEdit ? "Editar sede" : "Nueva sede"

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        {venue ? (
          <Button
            variant="ghost"
            size="sm"
            aria-label={`Editar la sede ${venue.name}`}
          >
            <Pencil aria-hidden />
            Editar
          </Button>
        ) : (
          <Button>
            <MapPinPlus aria-hidden />
            Nueva sede
          </Button>
        )}
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>
            Una cancha donde la organización programa partidos, con su
            dirección.
          </DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form noValidate onSubmit={form.handleSubmit(onSubmit)}>
            <div className="grid gap-4 py-4">
              <FormField
                control={form.control}
                name="name"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      Nombre <Required />
                    </FormLabel>
                    <FormControl>
                      <Input autoComplete="off" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="address"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      Calle y número <Required />
                    </FormLabel>
                    <FormControl>
                      <Input autoComplete="off" {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <div className="grid gap-4 sm:grid-cols-2">
                <FormField
                  control={form.control}
                  name="city"
                  render={({ field }) => (
                    <FormItem className="content-start">
                      <FormLabel>
                        Localidad <Required />
                      </FormLabel>
                      <FormControl>
                        <Input autoComplete="off" {...field} />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />
                <FormField
                  control={form.control}
                  name="province"
                  render={({ field }) => (
                    <FormItem className="content-start">
                      <FormLabel>
                        Provincia <Required />
                      </FormLabel>
                      <FormControl>
                        <Input autoComplete="off" {...field} />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />
              </div>
              <FormField
                control={form.control}
                name="maps_url"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Link del mapa</FormLabel>
                    <FormControl>
                      <Input
                        type="url"
                        inputMode="url"
                        placeholder="https://maps.app.goo.gl/…"
                        autoComplete="off"
                        spellCheck={false}
                        {...field}
                      />
                    </FormControl>
                    <FormDescription>
                      Opcional. Para que los equipos lleguen sin perderse.
                    </FormDescription>
                    <FormMessage />
                  </FormItem>
                )}
              />
            </div>

            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline" disabled={mutation.isPending}>
                  Cancelar
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={mutation.isPending}>
                {isEdit ? "Guardar" : "Cargar"}
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

export default VenueDialog
