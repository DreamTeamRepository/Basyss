import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Link as RouterLink } from "@tanstack/react-router"
import { useEffect } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { type GamePublic, GamesService } from "@/client"
import { stagesKey } from "@/components/Formats/queries"
import { homeKey } from "@/components/Home/queries"
import { membersQueryOptions } from "@/components/Organization/queries"
import { peopleQueryOptions } from "@/components/People/queries"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { DateInput } from "@/components/ui/date-input"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { venuesQueryOptions } from "@/components/Venues/queries"
import useCustomToast from "@/hooks/useCustomToast"
import { localParts, toApiDateTime } from "@/lib/schedule"
import { handleError } from "@/utils"

/** Árbitros por partido: los mismos que acepta el backend (`MAX_REFEREES`). */
export const MAX_REFEREES = 3
const NONE = "none"

const formSchema = z
  .object({
    day: z.string(),
    time: z.string(),
    venue: z.string(),
    scorekeeper: z.string(),
    referees: z
      .array(z.string())
      .max(MAX_REFEREES, { message: `Elegí hasta ${MAX_REFEREES} árbitros` }),
  })
  .superRefine((values, ctx) => {
    if (values.day && !values.time) {
      ctx.addIssue({
        code: "custom",
        path: ["time"],
        message: "Indicá la hora, o borrá el día",
      })
    }
    if (values.time && !values.day) {
      ctx.addIssue({
        code: "custom",
        path: ["day"],
        message: "Indicá el día, o borrá la hora",
      })
    }
  })

type FormData = z.infer<typeof formSchema>

const valuesOf = (game: GamePublic | null): FormData => {
  const when = game?.scheduled_at ? localParts(game.scheduled_at) : null
  return {
    day: when?.day ?? "",
    time: when?.time ?? "",
    venue: game?.venue_id ?? NONE,
    scorekeeper: game?.scorekeeper_user_id ?? NONE,
    referees: game?.referee_ids ?? [],
  }
}

const EmptyOption = ({
  children,
  to,
  orgSlug,
}: {
  children: string
  to:
    | "/$orgSlug/admin/sedes"
    | "/$orgSlug/admin/miembros"
    | "/$orgSlug/admin/personas"
  orgSlug: string
}) => (
  <FormDescription>
    {children}{" "}
    <RouterLink
      to={to}
      params={{ orgSlug }}
      className="font-medium text-foreground underline underline-offset-4"
    >
      Cargalos acá
    </RouterLink>
    .
  </FormDescription>
)

interface GameScheduleDialogProps {
  orgSlug: string
  tournamentId: string
  /** El partido a programar; sin partido, el diálogo está cerrado. */
  game: GamePublic | null
  /** "MKT vs. TyG · Fecha 1". */
  title: string
  onClose: () => void
}

/** Día y hora, sede, planillero y árbitros de un partido (administrador). */
const GameScheduleDialog = ({
  orgSlug,
  tournamentId,
  game,
  title,
  onClose,
}: GameScheduleDialogProps) => {
  const open = game !== null
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const venues = useQuery({ ...venuesQueryOptions(orgSlug), enabled: open })
  const members = useQuery({ ...membersQueryOptions(orgSlug), enabled: open })
  const referees = useQuery({
    ...peopleQueryOptions(orgSlug, { role: "referee" }),
    enabled: open,
  })
  const scorekeepers = (members.data?.data ?? []).filter(
    (member) => member.role === "scorekeeper",
  )

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onSubmit",
    defaultValues: valuesOf(game),
  })
  useEffect(() => {
    if (game) form.reset(valuesOf(game))
  }, [game, form])

  const mutation = useMutation({
    mutationFn: async (values: FormData) => {
      if (!game) throw new Error("Sin partido")
      return (
        await GamesService.updateGameSchedule({
          path: {
            org_slug: orgSlug,
            tournament_id: tournamentId,
            game_id: game.id,
          },
          body: {
            scheduled_at:
              values.day && values.time
                ? toApiDateTime(values.day, values.time)
                : null,
            venue_id: values.venue === NONE ? null : values.venue,
            scorekeeper_user_id:
              values.scorekeeper === NONE ? null : values.scorekeeper,
            referee_ids: values.referees,
          },
        })
      ).data
    },
    onSuccess: (saved) => {
      const warnings = saved.warnings?.length ?? 0
      showSuccessToast(
        warnings
          ? `Guardaste la programación de ${title}. Revisá ${warnings === 1 ? "el aviso" : `los ${warnings} avisos`}.`
          : `Guardaste la programación de ${title}`,
      )
      onClose()
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({
        queryKey: stagesKey(orgSlug, tournamentId),
      })
      queryClient.invalidateQueries({ queryKey: homeKey(orgSlug) })
    },
  })

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg">
        <Form {...form}>
          <form
            noValidate
            onSubmit={form.handleSubmit((values) => mutation.mutate(values))}
            className="flex flex-col gap-4"
          >
            <DialogHeader>
              <DialogTitle>Programar partido</DialogTitle>
              <DialogDescription>{title}</DialogDescription>
            </DialogHeader>

            <div className="grid grid-cols-2 gap-3">
              <FormField
                control={form.control}
                name="day"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Día</FormLabel>
                    <FormControl>
                      <DateInput {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name="time"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Hora</FormLabel>
                    <FormControl>
                      <Input type="time" step={300} {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
            </div>
            <p className="-mt-2 text-xs text-muted-foreground">
              Hora de Argentina.
            </p>

            <FormField
              control={form.control}
              name="venue"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Sede</FormLabel>
                  <Select value={field.value} onValueChange={field.onChange}>
                    <FormControl>
                      <SelectTrigger className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                    </FormControl>
                    <SelectContent>
                      <SelectItem value={NONE}>Sin sede</SelectItem>
                      {(venues.data?.data ?? []).map((venue) => (
                        <SelectItem key={venue.id} value={venue.id}>
                          {venue.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  {venues.data?.count === 0 && (
                    <EmptyOption to="/$orgSlug/admin/sedes" orgSlug={orgSlug}>
                      Todavía no hay sedes.
                    </EmptyOption>
                  )}
                  <FormMessage />
                </FormItem>
              )}
            />

            <FormField
              control={form.control}
              name="scorekeeper"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Planillero</FormLabel>
                  <Select value={field.value} onValueChange={field.onChange}>
                    <FormControl>
                      <SelectTrigger className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                    </FormControl>
                    <SelectContent>
                      <SelectItem value={NONE}>Sin planillero</SelectItem>
                      {scorekeepers.map((member) => (
                        <SelectItem key={member.user_id} value={member.user_id}>
                          {member.full_name || member.email}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  {members.data && scorekeepers.length === 0 && (
                    <EmptyOption
                      to="/$orgSlug/admin/miembros"
                      orgSlug={orgSlug}
                    >
                      Nadie tiene el rol planillero en la organización.
                    </EmptyOption>
                  )}
                  <FormMessage />
                </FormItem>
              )}
            />

            <FormField
              control={form.control}
              name="referees"
              render={({ field }) => {
                const selected = field.value
                const full = selected.length >= MAX_REFEREES
                const people = referees.data?.data ?? []
                return (
                  <FormItem>
                    <fieldset className="flex flex-col gap-2">
                      <legend className="mb-2 text-sm font-medium">
                        Árbitros{" "}
                        <span className="font-normal text-muted-foreground">
                          (hasta {MAX_REFEREES})
                        </span>
                      </legend>
                      {people.length > 0 && (
                        <ul className="flex max-h-48 flex-col overflow-y-auto rounded-md border">
                          {people.map((person) => {
                            const checked = selected.includes(person.person_id)
                            const id = `referee-${person.person_id}`
                            return (
                              <li
                                key={person.person_id}
                                className="flex min-h-11 items-center gap-3 border-b px-3 last:border-b-0"
                              >
                                <Checkbox
                                  id={id}
                                  checked={checked}
                                  disabled={!checked && full}
                                  onCheckedChange={(value) =>
                                    field.onChange(
                                      value
                                        ? [...selected, person.person_id]
                                        : selected.filter(
                                            (personId) =>
                                              personId !== person.person_id,
                                          ),
                                    )
                                  }
                                />
                                <label
                                  htmlFor={id}
                                  className="flex-1 py-2 text-sm"
                                >
                                  {person.first_name} {person.last_name}
                                </label>
                              </li>
                            )
                          })}
                        </ul>
                      )}
                    </fieldset>
                    {referees.data && people.length === 0 && (
                      <EmptyOption
                        to="/$orgSlug/admin/personas"
                        orgSlug={orgSlug}
                      >
                        Nadie tiene el rol árbitro en la organización.
                      </EmptyOption>
                    )}
                    <FormMessage />
                  </FormItem>
                )
              }}
            />

            <DialogFooter className="mt-2">
              <DialogClose asChild>
                <Button variant="outline" disabled={mutation.isPending}>
                  Cancelar
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={mutation.isPending}>
                Guardar
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

export default GameScheduleDialog
