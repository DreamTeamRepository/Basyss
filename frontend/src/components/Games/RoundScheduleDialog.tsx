import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { useEffect } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { GamesService, type RoundPublic } from "@/client"
import { stagesKey } from "@/components/Formats/queries"
import { homeKey } from "@/components/Home/queries"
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
import { gamesCount, staggeredTimes } from "@/lib/schedule"
import { handleError } from "@/utils"

const KEEP = "keep"
const MAX_INTERVAL = 12 * 60

const formSchema = z.object({
  day: z.string().min(1, { message: "Elegí el día" }),
  start: z.string().min(1, { message: "Indicá la hora del primer partido" }),
  interval: z
    .string()
    .trim()
    .min(1, { message: "Indicá cada cuántos minutos empieza un partido" })
    .refine(
      (value) =>
        /^\d+$/.test(value) &&
        Number(value) >= 0 &&
        Number(value) <= MAX_INTERVAL,
      { message: `Tiene que ser un número de 0 a ${MAX_INTERVAL}` },
    ),
  venue: z.string(),
})

type FormData = z.infer<typeof formSchema>

const DEFAULTS: FormData = {
  day: "",
  start: "19:00",
  interval: "90",
  venue: KEEP,
}

interface RoundScheduleDialogProps {
  orgSlug: string
  tournamentId: string
  groupId: string
  /** La fecha o ronda a programar; sin ella, el diálogo está cerrado. */
  round: RoundPublic | null
  /** Cómo se nombra cada partido en la vista previa ("MKT vs. TyG"). */
  gameLabel: (game: RoundPublic["games"][number]) => string
  onClose: () => void
}

/**
 * El atajo para programar una fecha entera: todos sus partidos el mismo día, uno detrás
 * del otro en el orden en que se muestran, y en la misma sede si se elige.
 */
const RoundScheduleDialog = ({
  orgSlug,
  tournamentId,
  groupId,
  round,
  gameLabel,
  onClose,
}: RoundScheduleDialogProps) => {
  const open = round !== null
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const venues = useQuery({ ...venuesQueryOptions(orgSlug), enabled: open })

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onSubmit",
    defaultValues: DEFAULTS,
  })
  useEffect(() => {
    if (round) form.reset(DEFAULTS)
  }, [round, form])

  const mutation = useMutation({
    mutationFn: async (values: FormData) => {
      if (!round) throw new Error("Sin fecha")
      return (
        await GamesService.scheduleRound({
          path: {
            org_slug: orgSlug,
            tournament_id: tournamentId,
            group_id: groupId,
            round_id: round.id,
          },
          body: {
            day: values.day,
            start_time: values.start,
            interval_minutes: Number(values.interval),
            venue_id: values.venue === KEEP ? null : values.venue,
          },
        })
      ).data
    },
    onSuccess: (fixture) => {
      const saved = fixture.rounds.find((r) => r.id === round?.id)
      const warnings = (saved?.games ?? []).reduce(
        (sum, game) => sum + (game.warnings?.length ? 1 : 0),
        0,
      )
      showSuccessToast(
        `Programaste la ${round?.name ?? "fecha"}${
          warnings
            ? `. ${warnings === 1 ? "Un partido tiene avisos" : `${warnings} partidos tienen avisos`}: revisalos.`
            : ""
        }`,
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

  const games = round?.games ?? []
  const [start, interval] = form.watch(["start", "interval"])
  const validInterval = /^\d+$/.test(interval ?? "")
  const times =
    start && validInterval
      ? staggeredTimes(start, Number(interval), games.length)
      : []
  const alreadyDated = games.filter((game) => game.scheduled_at).length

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
              <DialogTitle>Programar {round?.name}</DialogTitle>
              <DialogDescription>
                Los {gamesCount(games.length)} el mismo día, uno detrás del
                otro, en el orden en que se muestran. Los árbitros y el
                planillero se asignan en cada partido.
              </DialogDescription>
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
                name="start"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>Primer partido</FormLabel>
                    <FormControl>
                      <Input type="time" step={300} {...field} />
                    </FormControl>
                    <FormMessage />
                  </FormItem>
                )}
              />
            </div>

            <FormField
              control={form.control}
              name="interval"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Minutos entre partidos</FormLabel>
                  <FormControl>
                    <Input
                      inputMode="numeric"
                      className="w-full sm:w-32"
                      {...field}
                    />
                  </FormControl>
                  <FormDescription>
                    De un inicio al siguiente. Con 0, todos a la misma hora (en
                    canchas distintas).
                  </FormDescription>
                  <FormMessage />
                </FormItem>
              )}
            />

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
                      <SelectItem value={KEEP}>
                        La que ya tiene cada partido
                      </SelectItem>
                      {(venues.data?.data ?? []).map((venue) => (
                        <SelectItem key={venue.id} value={venue.id}>
                          {venue.name}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <FormMessage />
                </FormItem>
              )}
            />

            {times.length > 0 && (
              <div className="flex flex-col gap-1.5">
                <p className="text-sm font-medium">Quedaría así</p>
                <ol className="divide-y rounded-md border text-sm">
                  {games.map((game, index) => (
                    <li
                      key={game.id}
                      className="flex min-h-9 items-center gap-3 px-3 py-1.5"
                    >
                      <span className="w-12 shrink-0 font-medium tabular">
                        {times[index]}
                      </span>
                      <span className="min-w-0 truncate">
                        {gameLabel(game)}
                      </span>
                    </li>
                  ))}
                </ol>
              </div>
            )}
            {alreadyDated > 0 && (
              <p className="text-sm text-muted-foreground">
                {alreadyDated === games.length
                  ? "Todos los partidos ya tienen día: se reprograman."
                  : `${gamesCount(alreadyDated)} ya ${alreadyDated === 1 ? "tiene" : "tienen"} día: se reprograman.`}
              </p>
            )}

            <DialogFooter className="mt-2">
              <DialogClose asChild>
                <Button variant="outline" disabled={mutation.isPending}>
                  Cancelar
                </Button>
              </DialogClose>
              <LoadingButton type="submit" loading={mutation.isPending}>
                Programar
              </LoadingButton>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

export default RoundScheduleDialog
