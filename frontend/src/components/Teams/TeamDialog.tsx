import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Pencil, Plus } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { type TeamCreate, type TeamPublic, TeamsService } from "@/client"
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
import { teamsKey } from "./queries"

const SHORT_NAME_MAX = 6

const formSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, { message: "Escribí el nombre del equipo" })
    .max(100, { message: "Tiene que tener hasta 100 caracteres" }),
  short_name: z
    .string()
    .trim()
    .min(1, { message: "Escribí la sigla, por ejemplo MKT" })
    .max(SHORT_NAME_MAX, {
      message: `La sigla tiene que tener hasta ${SHORT_NAME_MAX} caracteres`,
    }),
})

type FormData = z.infer<typeof formSchema>

const FIELDS = [
  "name",
  "short_name",
] as const satisfies readonly (keyof FormData)[]

const valuesOf = (team?: TeamPublic): FormData => ({
  name: team?.name ?? "",
  short_name: team?.short_name ?? "",
})

const Required = () => (
  <>
    <span className="text-destructive" aria-hidden>
      *
    </span>
    <span className="sr-only">(obligatorio)</span>
  </>
)

interface TeamDialogProps {
  orgSlug: string
  /** Sin equipo, el diálogo da de alta uno nuevo. */
  team?: TeamPublic
}

/** Alta o edición de un equipo, en un diálogo con su botón. */
const TeamDialog = ({ orgSlug, team }: TeamDialogProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const isEdit = Boolean(team)

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    // Valida al enviar: si los errores aparecen al salir de un campo, el formulario se
    // reacomoda y se pierde el clic que el usuario estaba haciendo.
    mode: "onSubmit",
    criteriaMode: "all",
    defaultValues: valuesOf(team),
  })

  const mutation = useMutation({
    mutationFn: async (data: TeamCreate) =>
      team
        ? (
            await TeamsService.updateTeam({
              path: { org_slug: orgSlug, team_id: team.id },
              body: data,
            })
          ).data
        : (
            await TeamsService.createTeam({
              path: { org_slug: orgSlug },
              body: data,
            })
          ).data,
    onSuccess: (saved) => {
      showSuccessToast(
        isEdit
          ? `Guardaste los cambios de ${saved.name}`
          : `Cargaste el equipo ${saved.name}`,
      )
      form.reset(isEdit ? valuesOf(saved) : valuesOf())
      setIsOpen(false)
    },
    onError: (error) => {
      // 409: el nombre o la sigla ya los usa otro equipo. 422: un dato que el backend rechazó.
      const message = extractErrorMessage(error)
      const field =
        httpStatus(error) === 409
          ? message.includes("sigla")
            ? "short_name"
            : "name"
          : validationField(error, FIELDS)
      if (field) {
        form.setError(field, { message })
        return
      }
      handleError.call(showErrorToast, error)
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: teamsKey(orgSlug) })
    },
  })

  const onSubmit = (data: FormData) => {
    mutation.mutate({ name: data.name, short_name: data.short_name })
  }

  const onOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (open) form.reset(valuesOf(team))
  }

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        {team ? (
          <Button
            variant="ghost"
            size="sm"
            aria-label={`Editar el equipo ${team.name}`}
          >
            <Pencil aria-hidden />
            <span className="hidden lg:inline">Editar</span>
          </Button>
        ) : (
          <Button>
            <Plus aria-hidden />
            Nuevo equipo
          </Button>
        )}
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{isEdit ? "Editar equipo" : "Nuevo equipo"}</DialogTitle>
          <DialogDescription>
            Un equipo de la organización, que puede jugar en varios torneos.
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
                name="short_name"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      Sigla <Required />
                    </FormLabel>
                    <FormControl>
                      <Input
                        autoComplete="off"
                        spellCheck={false}
                        className="max-w-40"
                        {...field}
                      />
                    </FormControl>
                    <FormDescription>
                      Hasta {SHORT_NAME_MAX} caracteres. Es la que se ve en el
                      marcador y en las tablas.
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

export default TeamDialog
