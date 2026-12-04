import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Pencil, Plus } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { type SeasonCreate, type SeasonPublic, SeasonsService } from "@/client"
import { httpStatus, validationField } from "@/components/People/errors"
import { Required } from "@/components/People/IdentityFields"
import { Button } from "@/components/ui/button"
import { DateInput } from "@/components/ui/date-input"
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
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { extractErrorMessage, handleError } from "@/utils"
import { seasonsKey } from "./queries"

const formSchema = z
  .object({
    name: z
      .string()
      .trim()
      .min(1, { message: "Escribí un nombre, por ejemplo 2027" })
      .max(100, { message: "Usá hasta 100 caracteres" }),
    starts_on: z.string(),
    ends_on: z.string(),
  })
  .refine(
    (data) =>
      !data.starts_on || !data.ends_on || data.ends_on >= data.starts_on,
    {
      message: "La fecha de fin no puede ser anterior a la de inicio",
      path: ["ends_on"],
    },
  )

type FormData = z.infer<typeof formSchema>

const FIELDS = [
  "name",
  "starts_on",
  "ends_on",
] as const satisfies readonly (keyof FormData)[]

const toForm = (season?: SeasonPublic): FormData => ({
  name: season?.name ?? "",
  starts_on: season?.starts_on ?? "",
  ends_on: season?.ends_on ?? "",
})

interface SeasonDialogProps {
  orgSlug: string
  /** Sin temporada, el diálogo crea una nueva. */
  season?: SeasonPublic
}

/** Alta o edición de una temporada, con su botón. */
const SeasonDialog = ({ orgSlug, season }: SeasonDialogProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const editing = Boolean(season)

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    // Valida al enviar: si los errores aparecen al salir de un campo, el formulario se
    // reacomoda y se pierde el clic que el usuario estaba haciendo.
    mode: "onSubmit",
    criteriaMode: "all",
    defaultValues: toForm(season),
  })

  const mutation = useMutation({
    mutationFn: async (body: SeasonCreate) =>
      season
        ? (
            await SeasonsService.updateSeason({
              path: { org_slug: orgSlug, season_id: season.id },
              body,
            })
          ).data
        : (
            await SeasonsService.createSeason({
              path: { org_slug: orgSlug },
              body,
            })
          ).data,
    onSuccess: (saved) => {
      showSuccessToast(
        editing
          ? `Guardaste la temporada ${saved.name}`
          : `Creaste la temporada ${saved.name}`,
      )
      setIsOpen(false)
    },
    onError: (error) => {
      // 409: el nombre ya existe. 422 o 400: un dato que el backend rechazó.
      const field =
        httpStatus(error) === 409
          ? "name"
          : httpStatus(error) === 400
            ? "ends_on"
            : validationField(error, FIELDS)
      if (field) {
        form.setError(field, { message: extractErrorMessage(error) })
        return
      }
      handleError.call(showErrorToast, error)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: seasonsKey(orgSlug) })
    },
  })

  const onSubmit = (data: FormData) => {
    mutation.mutate({
      name: data.name,
      starts_on: data.starts_on || null,
      ends_on: data.ends_on || null,
    })
  }

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    // Al abrir arranca de cero o con los datos actuales, aunque hayan cambiado.
    if (open) form.reset(toForm(season))
  }

  const title = editing ? "Editar temporada" : "Nueva temporada"

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        {season ? (
          <Button
            variant="ghost"
            size="sm"
            aria-label={`Editar la temporada ${season.name}`}
          >
            <Pencil aria-hidden />
            Editar
          </Button>
        ) : (
          <Button>
            <Plus aria-hidden />
            Nueva temporada
          </Button>
        )}
      </DialogTrigger>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>
            El período en que se agrupan los torneos. Las fechas son opcionales.
          </DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form onSubmit={form.handleSubmit(onSubmit)} noValidate>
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
              <div className="grid gap-4 sm:grid-cols-2">
                <FormField
                  control={form.control}
                  name="starts_on"
                  render={({ field }) => (
                    <FormItem className="content-start">
                      <FormLabel>Inicio</FormLabel>
                      <FormControl>
                        <DateInput {...field} />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />
                <FormField
                  control={form.control}
                  name="ends_on"
                  render={({ field }) => (
                    <FormItem className="content-start">
                      <FormLabel>Fin</FormLabel>
                      <FormControl>
                        <DateInput {...field} />
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />
              </div>
            </div>

            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline" disabled={mutation.isPending}>
                  Cancelar
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={mutation.isPending}>
                {editing ? "Guardar" : "Crear"}
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

export default SeasonDialog
