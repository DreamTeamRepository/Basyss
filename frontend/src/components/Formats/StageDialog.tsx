import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Plus } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { type StagePublic, StagesService } from "@/client"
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
import { stagesKey } from "./queries"

const formSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, { message: "Escribí el nombre de la fase" })
    .max(100, { message: "Tiene que tener hasta 100 caracteres" }),
})

type FormData = z.infer<typeof formSchema>

interface StageDialogProps {
  orgSlug: string
  tournamentId: string
  /** Sin fase, el diálogo crea una nueva (con su botón); con fase, la renombra. */
  stage?: StagePublic
  /** Para abrirlo desde un menú (al renombrar). */
  open?: boolean
  onOpenChange?: (open: boolean) => void
}

/** Alta o cambio de nombre de una fase. */
const StageDialog = ({
  orgSlug,
  tournamentId,
  stage,
  open,
  onOpenChange,
}: StageDialogProps) => {
  const [ownOpen, setOwnOpen] = useState(false)
  const isOpen = open ?? ownOpen
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onSubmit",
    defaultValues: { name: stage?.name ?? "" },
  })

  const setOpen = (value: boolean) => {
    if (value) form.reset({ name: stage?.name ?? "" })
    setOwnOpen(value)
    onOpenChange?.(value)
  }

  const mutation = useMutation({
    mutationFn: async (data: FormData) => {
      const path = { org_slug: orgSlug, tournament_id: tournamentId }
      return stage
        ? (
            await StagesService.updateStage({
              path: { ...path, stage_id: stage.id },
              body: data,
            })
          ).data
        : (await StagesService.createStage({ path, body: data })).data
    },
    onSuccess: (saved) => {
      showSuccessToast(
        stage
          ? `Renombraste la fase ${saved.name}`
          : `Agregaste la fase ${saved.name}`,
      )
      setOpen(false)
    },
    onError: (error) => {
      if (
        httpStatus(error) === 409 ||
        validationField(error, ["name"] as const)
      ) {
        form.setError("name", { message: extractErrorMessage(error) })
        return
      }
      handleError.call(showErrorToast, error)
    },
    onSettled: () => {
      queryClient.invalidateQueries({
        queryKey: stagesKey(orgSlug, tournamentId),
      })
    },
  })

  return (
    <Dialog open={isOpen} onOpenChange={setOpen}>
      {!stage && (
        <DialogTrigger asChild>
          <Button>
            <Plus aria-hidden />
            Nueva fase
          </Button>
        </DialogTrigger>
      )}
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>{stage ? "Renombrar fase" : "Nueva fase"}</DialogTitle>
          <DialogDescription>
            {stage
              ? "El nombre se ve en el fixture y en los cupos que salen de esta fase."
              : "Las fases se juegan una después de otra. La nueva va al final."}
          </DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form
            noValidate
            onSubmit={form.handleSubmit((data) => mutation.mutate(data))}
          >
            <div className="grid gap-4 py-4">
              <FormField
                control={form.control}
                name="name"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Nombre</FormLabel>
                    <FormControl>
                      <Input autoComplete="off" {...field} />
                    </FormControl>
                    {!stage && (
                      <FormDescription>
                        Por ejemplo, Fase regular o Fase final.
                      </FormDescription>
                    )}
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
                {stage ? "Guardar" : "Agregar"}
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

export default StageDialog
