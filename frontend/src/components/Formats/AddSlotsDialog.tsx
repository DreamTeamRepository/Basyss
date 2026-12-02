import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Plus } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
  type GroupPublic,
  GroupsService,
  type RegistrationPublic,
  type StagePublic,
} from "@/client"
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
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { LoadingButton } from "@/components/ui/loading-button"
import { RadioGroup } from "@/components/ui/radio-group"
import useCustomToast from "@/hooks/useCustomToast"
import { earlierGroups, freeRange, slotsLabel } from "@/lib/formats"
import { extractErrorMessage } from "@/utils"
import { Choice, PositionsFields, TeamPicker } from "./fields"
import { stagesKey } from "./queries"
import {
  refineSlots,
  type SlotsMode,
  type SlotsValues,
  slotsBody,
  slotsErrorField,
  slotsShape,
} from "./slotsForm"

const formSchema = z.object(slotsShape).superRefine(refineSlots)

interface AddSlotsDialogProps {
  orgSlug: string
  tournamentId: string
  stage: StagePublic
  stages: StagePublic[]
  group: GroupPublic
  registrations: RegistrationPublic[]
}

/** Sumar cupos al final de un cuadro: equipos inscriptos o posiciones de otro cuadro. */
const AddSlotsDialog = ({
  orgSlug,
  tournamentId,
  stage,
  stages,
  group,
  registrations,
}: AddSlotsDialogProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()
  const sources = earlierGroups(stages, stage)
  const taken = new Set(
    stage.groups.flatMap((other) =>
      other.slots.map((slot) => slot.registration_id),
    ),
  )
  const available = registrations.filter((r) => !taken.has(r.id))

  const defaults = (): SlotsValues => {
    const source = sources[0]
    const range = source ? freeRange(stages, source.group) : null
    const mode: SlotsMode =
      sources.length && range
        ? "positions"
        : available.length
          ? "teams"
          : "later"
    return {
      mode,
      registration_ids: [],
      source_group_id: source?.group.id ?? "",
      from_position: range ? String(range.from) : "",
      to_position: range ? String(range.to) : "",
    }
  }

  const form = useForm<SlotsValues>({
    resolver: zodResolver(formSchema),
    mode: "onSubmit",
    defaultValues: defaults(),
  })
  const mode = form.watch("mode")

  const onOpenChange = (open: boolean) => {
    if (open) form.reset(defaults())
    setIsOpen(open)
  }

  const mutation = useMutation({
    mutationFn: async (data: SlotsValues) => {
      const body = slotsBody(data)
      if (!body) throw new Error("Elegí qué cupos sumar")
      return (
        await GroupsService.addSlots({
          path: {
            org_slug: orgSlug,
            tournament_id: tournamentId,
            group_id: group.id,
          },
          body,
        })
      ).data
    },
    onSuccess: (saved) => {
      const added = saved.slots.length - group.slots.length
      showSuccessToast(`Sumaste ${slotsLabel(added)} a ${saved.name}`)
      setIsOpen(false)
    },
    onError: (error) => {
      const message = extractErrorMessage(error)
      form.setError(slotsErrorField(message) ?? "root", { message })
    },
    onSettled: () => {
      queryClient.invalidateQueries({
        queryKey: stagesKey(orgSlug, tournamentId),
      })
    },
  })

  const onSourceChange = (groupId: string) => {
    const source = sources.find((s) => s.group.id === groupId)
    const range = source ? freeRange(stages, source.group) : null
    if (range) {
      form.setValue("from_position", String(range.from))
      form.setValue("to_position", String(range.to))
    }
  }

  const nothing = available.length === 0 && sources.length === 0

  return (
    <Dialog open={isOpen} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button
          variant="ghost"
          size="sm"
          aria-label={`Agregar cupos a ${group.name}`}
        >
          <Plus aria-hidden />
          Agregar cupos
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>Agregar cupos</DialogTitle>
          <DialogDescription>
            Los cupos nuevos van al final de {group.name}.
          </DialogDescription>
        </DialogHeader>
        {nothing ? (
          <div className="flex flex-col gap-4">
            <p className="text-sm text-muted-foreground">
              Todos los equipos inscriptos ya tienen cupo en {stage.name}, y no
              hay cuadros en fases anteriores de los que tomar posiciones.
            </p>
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline">Listo</Button>
              </DialogClose>
            </DialogFooter>
          </div>
        ) : (
          <Form {...form}>
            <form
              noValidate
              onSubmit={form.handleSubmit((data) => mutation.mutate(data))}
            >
              <div className="grid gap-5 py-4">
                <FormField
                  control={form.control}
                  name="mode"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>Qué sumar</FormLabel>
                      <FormControl>
                        <RadioGroup
                          value={field.value}
                          onValueChange={field.onChange}
                          className="grid gap-2"
                        >
                          {available.length > 0 && (
                            <Choice
                              id="slots-mode-teams"
                              value="teams"
                              label="Equipos inscriptos"
                            />
                          )}
                          {sources.length > 0 && (
                            <Choice
                              id="slots-mode-positions"
                              value="positions"
                              label="Posiciones de un cuadro anterior"
                            />
                          )}
                        </RadioGroup>
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />
                {mode === "teams" && (
                  <FormField
                    control={form.control}
                    name="registration_ids"
                    render={({ field, fieldState }) => (
                      <FormItem>
                        <TeamPicker
                          id="slots-teams"
                          registrations={available}
                          value={field.value}
                          onChange={field.onChange}
                          invalid={Boolean(fieldState.error)}
                        />
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                )}
                {mode === "positions" && (
                  <PositionsFields
                    control={form.control}
                    sources={sources}
                    onSourceChange={onSourceChange}
                  />
                )}
                {form.formState.errors.root && (
                  <p role="alert" className="text-sm text-destructive">
                    {form.formState.errors.root.message}
                  </p>
                )}
              </div>
              <DialogFooter>
                <DialogClose asChild>
                  <Button variant="outline" disabled={mutation.isPending}>
                    Cancelar
                  </Button>
                </DialogClose>
                <LoadingButton type="submit" loading={mutation.isPending}>
                  Agregar
                </LoadingButton>
              </DialogFooter>
            </form>
          </Form>
        )}
      </DialogContent>
    </Dialog>
  )
}

export default AddSlotsDialog
