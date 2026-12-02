import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Plus } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
  type GroupCreate,
  type GroupPublic,
  GroupsService,
  type RegistrationPublic,
  type StagePublic,
  StagesService,
} from "@/client"
import { httpStatus } from "@/components/People/errors"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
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
import { RadioGroup } from "@/components/ui/radio-group"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import useCustomToast from "@/hooks/useCustomToast"
import {
  BEST_OF_OPTIONS,
  bestOfLabel,
  earlierGroups,
  freeRange,
  homeCourtHint,
} from "@/lib/formats"
import { extractErrorMessage } from "@/utils"
import { Choice, PositionsFields, TeamPicker } from "./fields"
import { stagesKey } from "./queries"
import {
  refineSlots,
  type SlotsMode,
  slotsBody,
  slotsErrorField,
  slotsShape,
} from "./slotsForm"

const formSchema = z
  .object({
    name: z
      .string()
      .trim()
      .min(1, { message: "Escribí el nombre del cuadro" })
      .max(100, { message: "Tiene que tener hasta 100 caracteres" }),
    format: z.enum(["round_robin", "knockout"]),
    legs: z.enum(["1", "2"]),
    best_of: z.enum(["1", "3", "5", "7"]),
    reseeding: z.enum(["fixed", "best_vs_worst"]),
    third_place: z.boolean(),
    ...slotsShape,
  })
  .superRefine(refineSlots)

type FormData = z.infer<typeof formSchema>

interface GroupDialogProps {
  orgSlug: string
  tournamentId: string
  stage: StagePublic
  /** Todas las fases del torneo: las anteriores pueden dar posiciones. */
  stages: StagePublic[]
  registrations: RegistrationPublic[]
  /** Sin cuadro, el diálogo crea uno nuevo (con su botón); con cuadro, lo edita. */
  group?: GroupPublic
  open?: boolean
  onOpenChange?: (open: boolean) => void
}

/** Alta o edición de un cuadro: nombre, formato y sus opciones, y sus primeros cupos. */
const GroupDialog = ({
  orgSlug,
  tournamentId,
  stage,
  stages,
  registrations,
  group,
  open,
  onOpenChange,
}: GroupDialogProps) => {
  const [ownOpen, setOwnOpen] = useState(false)
  const isOpen = open ?? ownOpen
  const queryClient = useQueryClient()
  const { showSuccessToast } = useCustomToast()
  const sources = earlierGroups(stages, stage)
  // Los equipos que ya juegan un cuadro de esta fase no se ofrecen.
  const taken = new Set(
    stage.groups.flatMap((other) =>
      other.slots.map((slot) => slot.registration_id),
    ),
  )
  const available = registrations.filter((r) => !taken.has(r.id))
  const locked = Boolean(group?.has_fixture)

  const defaults = (): FormData => {
    const source = sources[0]
    const range = source ? freeRange(stages, source.group) : null
    const mode: SlotsMode =
      sources.length && range
        ? "positions"
        : available.length
          ? "teams"
          : "later"
    return {
      name: group?.name ?? (stage.groups.length ? "" : stage.name),
      format: group?.format ?? "round_robin",
      legs: group?.legs === 2 ? "2" : "1",
      best_of: String(group?.best_of ?? 1) as FormData["best_of"],
      reseeding: group?.reseeding ?? "fixed",
      third_place: group?.third_place ?? false,
      mode,
      registration_ids: available.map((r) => r.id),
      source_group_id: source?.group.id ?? "",
      from_position: range ? String(range.from) : "",
      to_position: range ? String(range.to) : "",
    }
  }

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onSubmit",
    defaultValues: defaults(),
  })
  const format = form.watch("format")
  const mode = form.watch("mode")
  const bestOf = form.watch("best_of")

  const setOpen = (value: boolean) => {
    if (value) form.reset(defaults())
    setOwnOpen(value)
    onOpenChange?.(value)
  }

  const mutation = useMutation({
    mutationFn: async (data: FormData) => {
      const options = {
        name: data.name,
        format: data.format,
        legs: Number(data.legs),
        best_of: Number(data.best_of),
        reseeding: data.reseeding,
        third_place: data.third_place,
      }
      const path = { org_slug: orgSlug, tournament_id: tournamentId }
      if (group) {
        return (
          await GroupsService.updateGroup({
            path: { ...path, group_id: group.id },
            // Con fixture, solo el nombre.
            body: locked ? { name: data.name } : options,
          })
        ).data
      }
      const body: GroupCreate = { ...options, slots: slotsBody(data) }
      return (
        await StagesService.createGroup({
          path: { ...path, stage_id: stage.id },
          body,
        })
      ).data
    },
    onSuccess: (saved) => {
      showSuccessToast(
        group
          ? `Guardaste los cambios de ${saved.name}`
          : `Agregaste el cuadro ${saved.name} a ${stage.name}`,
      )
      setOpen(false)
    },
    onError: (error) => {
      const message = extractErrorMessage(error)
      if (httpStatus(error) === 409 && message.startsWith("Ya hay un cuadro")) {
        form.setError("name", { message })
        return
      }
      if (message.includes("tercer puesto")) {
        form.setError("third_place", { message })
        return
      }
      const field = slotsErrorField(message)
      form.setError(field ?? "root", { message })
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

  return (
    <Dialog open={isOpen} onOpenChange={setOpen}>
      {!group && (
        <DialogTrigger asChild>
          <Button variant="outline" size="sm">
            <Plus aria-hidden />
            Nuevo cuadro
          </Button>
        </DialogTrigger>
      )}
      <DialogContent className="max-h-[90vh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{group ? "Editar cuadro" : "Nuevo cuadro"}</DialogTitle>
          <DialogDescription>
            {group
              ? `Un cuadro de ${stage.name}.`
              : `Los cuadros de ${stage.name} se juegan en paralelo.`}
          </DialogDescription>
        </DialogHeader>
        <Form {...form}>
          <form
            noValidate
            onSubmit={form.handleSubmit((data) => mutation.mutate(data))}
          >
            <div className="grid gap-5 py-4">
              <FormField
                control={form.control}
                name="name"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Nombre</FormLabel>
                    <FormControl>
                      <Input autoComplete="off" {...field} />
                    </FormControl>
                    <FormDescription>
                      Por ejemplo, Copa de Oro o Zona A.
                    </FormDescription>
                    <FormMessage />
                  </FormItem>
                )}
              />

              {locked && (
                <p className="rounded-md bg-muted px-3 py-2 text-sm text-muted-foreground">
                  Este cuadro ya tiene el fixture generado. Para cambiar el
                  formato, primero borrá el fixture del cuadro.
                </p>
              )}

              <FormField
                control={form.control}
                name="format"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Formato</FormLabel>
                    <FormControl>
                      <RadioGroup
                        value={field.value}
                        onValueChange={field.onChange}
                        disabled={locked}
                        className="grid gap-2 sm:grid-cols-2"
                      >
                        <Choice
                          id="group-format-rr"
                          value="round_robin"
                          label="Todos contra todos"
                          hint="Fechas y tabla de posiciones."
                          disabled={locked}
                        />
                        <Choice
                          id="group-format-ko"
                          value="knockout"
                          label="Eliminación"
                          hint="Cruces: el que pierde queda afuera."
                          disabled={locked}
                        />
                      </RadioGroup>
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />

              {format === "round_robin" ? (
                <FormField
                  control={form.control}
                  name="legs"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>Ruedas</FormLabel>
                      <FormControl>
                        <RadioGroup
                          value={field.value}
                          onValueChange={field.onChange}
                          disabled={locked}
                          className="grid gap-2 sm:grid-cols-2"
                        >
                          <Choice
                            id="group-legs-1"
                            value="1"
                            label="A una rueda"
                            hint="Cada equipo enfrenta una vez a cada otro."
                            disabled={locked}
                          />
                          <Choice
                            id="group-legs-2"
                            value="2"
                            label="A dos ruedas"
                            hint="Ida y vuelta, con la localía invertida."
                            disabled={locked}
                          />
                        </RadioGroup>
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />
              ) : (
                <>
                  <FormField
                    control={form.control}
                    name="best_of"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Partidos por cruce</FormLabel>
                        <Select
                          value={field.value}
                          onValueChange={field.onChange}
                          disabled={locked}
                        >
                          <FormControl>
                            <SelectTrigger className="w-full sm:w-56">
                              <SelectValue />
                            </SelectTrigger>
                          </FormControl>
                          <SelectContent>
                            {BEST_OF_OPTIONS.map((option) => (
                              <SelectItem key={option} value={String(option)}>
                                {bestOfLabel(option)}
                              </SelectItem>
                            ))}
                          </SelectContent>
                        </Select>
                        <FormDescription>
                          Todos los cruces de la llave igual.{" "}
                          {homeCourtHint(Number(bestOf))}
                        </FormDescription>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <FormField
                    control={form.control}
                    name="reseeding"
                    render={({ field }) => (
                      <FormItem>
                        <FormLabel>Reacomodo</FormLabel>
                        <FormControl>
                          <RadioGroup
                            value={field.value}
                            onValueChange={field.onChange}
                            disabled={locked}
                            className="grid gap-2"
                          >
                            <Choice
                              id="group-reseeding-fixed"
                              value="fixed"
                              label="Llave fija"
                              hint="Los cruces de cada ronda se saben desde el principio (por ejemplo, 1-4 y 2-3)."
                              disabled={locked}
                            />
                            <Choice
                              id="group-reseeding-bvw"
                              value="best_vs_worst"
                              label="Mejor contra peor"
                              hint="En cada ronda, el mejor clasificado que sigue enfrenta al peor."
                              disabled={locked}
                            />
                          </RadioGroup>
                        </FormControl>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                  <FormField
                    control={form.control}
                    name="third_place"
                    render={({ field }) => (
                      <FormItem>
                        <div className="flex items-start gap-3">
                          <FormControl>
                            <Checkbox
                              checked={field.value}
                              onCheckedChange={(value) =>
                                field.onChange(value === true)
                              }
                              disabled={locked}
                              className="mt-0.5"
                            />
                          </FormControl>
                          <div className="grid gap-0.5">
                            <FormLabel className="font-medium">
                              Partido por el tercer puesto
                            </FormLabel>
                            <FormDescription className="text-xs">
                              Entre los perdedores de las semifinales. Necesita
                              al menos 4 cupos.
                            </FormDescription>
                          </div>
                        </div>
                        <FormMessage />
                      </FormItem>
                    )}
                  />
                </>
              )}

              {!group && (
                <FormField
                  control={form.control}
                  name="mode"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>Equipos</FormLabel>
                      <FormControl>
                        <RadioGroup
                          value={field.value}
                          onValueChange={field.onChange}
                          className="grid gap-2"
                        >
                          {available.length > 0 && (
                            <Choice
                              id="group-mode-teams"
                              value="teams"
                              label="Equipos inscriptos"
                              hint="Elegí cuáles; quedan en ese orden y después lo podés cambiar."
                            />
                          )}
                          {sources.length > 0 && (
                            <Choice
                              id="group-mode-positions"
                              value="positions"
                              label="Posiciones de un cuadro anterior"
                              hint="Por ejemplo, del 1° al 4° de Fase regular. Se definen cuando termina ese cuadro."
                            />
                          )}
                          <Choice
                            id="group-mode-later"
                            value="later"
                            label="Los agrego después"
                          />
                        </RadioGroup>
                      </FormControl>
                      <FormMessage />
                    </FormItem>
                  )}
                />
              )}

              {!group && mode === "teams" && (
                <FormField
                  control={form.control}
                  name="registration_ids"
                  render={({ field, fieldState }) => (
                    <FormItem>
                      <div className="flex items-center justify-between gap-2">
                        <p className="text-sm text-muted-foreground tabular">
                          {field.value.length} de {available.length} elegidos
                        </p>
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={() =>
                            field.onChange(
                              field.value.length === available.length
                                ? []
                                : available.map((r) => r.id),
                            )
                          }
                        >
                          {field.value.length === available.length
                            ? "Ninguno"
                            : "Todos"}
                        </Button>
                      </div>
                      <TeamPicker
                        id="group-teams"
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

              {!group && mode === "positions" && (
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
                {group ? "Guardar" : "Agregar"}
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

export default GroupDialog
