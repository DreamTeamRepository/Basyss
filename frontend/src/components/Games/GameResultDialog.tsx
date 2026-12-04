import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { Plus } from "lucide-react"
import { useEffect } from "react"
import { useFieldArray, useForm } from "react-hook-form"
import { z } from "zod"

import {
  type GamePublic,
  type GameStatus,
  GamesService,
  type Outcome,
  type Side,
} from "@/client"
import { stagesKey } from "@/components/Formats/queries"
import { homeKey } from "@/components/Home/queries"
import { tournamentQueryOptions } from "@/components/Tournaments/queries"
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
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"
import { myGamesQueryOptions } from "./queries"

export const STATUS_LABELS: Record<GameStatus, string> = {
  scheduled: "Programado",
  live: "En juego",
  final: "Finalizado",
  closed: "Cerrado",
}

const OUTCOME_LABELS: Record<Outcome, string> = {
  played: "Jugado",
  forfeit: "W.O. (20 a 0)",
  default_loss: "Derrota por default",
}

/** Los cambios de estado que puede pedir cada uno (los mismos que acepta el backend,
 * `app/domain/game_status.py`). */
const statusActions = (
  status: GameStatus,
  isAdmin: boolean,
): Array<{ target: GameStatus; label: string }> => {
  switch (status) {
    case "scheduled":
      return [{ target: "live", label: "Poner en juego" }]
    case "live":
      return [{ target: "final", label: "Finalizar" }]
    case "final":
      return isAdmin ? [{ target: "closed", label: "Cerrar partido" }] : []
    case "closed":
      return isAdmin ? [{ target: "final", label: "Reabrir" }] : []
  }
}

const score = z
  .string()
  .regex(/^\d{1,3}$/, { message: "Un número de 0 a 999" })
  .or(z.literal(""))

const formSchema = z
  .object({
    outcome: z.enum(["played", "forfeit", "default_loss"]),
    home: score,
    away: score,
    loser: z.enum(["home", "away", ""]),
    withPeriods: z.boolean(),
    periods: z.array(z.object({ home: score, away: score })),
  })
  .superRefine((values, ctx) => {
    if (values.outcome !== "played" && !values.loser) {
      ctx.addIssue({
        code: "custom",
        path: ["loser"],
        message: "Elegí qué equipo perdió",
      })
    }
    if (values.outcome !== "forfeit") {
      for (const side of ["home", "away"] as const) {
        if (!values[side]) {
          ctx.addIssue({
            code: "custom",
            path: [side],
            message: "Cargá los tantos",
          })
        }
      }
    }
  })

type FormData = z.infer<typeof formSchema>

const emptyPeriods = (count: number) =>
  Array.from({ length: count }, () => ({ home: "", away: "" }))

const valuesOf = (game: GamePublic | null, periodCount: number): FormData => ({
  outcome: game?.outcome ?? "played",
  home: game?.home_score?.toString() ?? "",
  away: game?.away_score?.toString() ?? "",
  loser: game?.loser_side ?? "",
  withPeriods: Boolean(game?.periods?.length),
  periods: game?.periods?.length
    ? game.periods.map(([home, away]) => ({
        home: String(home),
        away: String(away),
      }))
    : emptyPeriods(periodCount),
})

const toNumber = (value: string) => (value === "" ? null : Number(value))

interface GameResultDialogProps {
  orgSlug: string
  tournamentId: string
  /** Sin partido, el diálogo está cerrado. */
  game: GamePublic | null
  /** "MKT vs. TyG · Fecha 1". */
  title: string
  isAdmin: boolean
  onClose: () => void
}

/** Resultado y estado de un partido: el planillero del partido y el administrador. */
const GameResultDialog = ({
  orgSlug,
  tournamentId,
  game,
  title,
  isAdmin,
  onClose,
}: GameResultDialogProps) => {
  const open = game !== null
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const tournament = useQuery({
    ...tournamentQueryOptions(orgSlug, tournamentId),
    enabled: open,
  })
  const periodCount = tournament.data?.effective_ruleset.period_count ?? 4

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    defaultValues: valuesOf(game, periodCount),
  })
  const periods = useFieldArray({ control: form.control, name: "periods" })
  useEffect(() => {
    if (game) form.reset(valuesOf(game, periodCount))
  }, [game, periodCount, form])

  const outcome = form.watch("outcome")
  const withPeriods = form.watch("withPeriods")
  const path = {
    org_slug: orgSlug,
    tournament_id: tournamentId,
    game_id: game?.id ?? "",
  }
  const refresh = () => {
    queryClient.invalidateQueries({
      queryKey: stagesKey(orgSlug, tournamentId),
    })
    queryClient.invalidateQueries({
      queryKey: myGamesQueryOptions(orgSlug).queryKey,
    })
    queryClient.invalidateQueries({ queryKey: homeKey(orgSlug) })
  }

  const save = useMutation({
    mutationFn: async (values: FormData) =>
      (
        await GamesService.saveGameResult({
          path,
          body: {
            outcome: values.outcome,
            home_score:
              values.outcome === "forfeit" ? null : toNumber(values.home),
            away_score:
              values.outcome === "forfeit" ? null : toNumber(values.away),
            loser_side:
              values.outcome === "played" ? null : (values.loser as Side),
            periods:
              values.outcome !== "forfeit" && values.withPeriods
                ? values.periods.map(
                    (p) => [Number(p.home), Number(p.away)] as [number, number],
                  )
                : null,
          },
        })
      ).data,
    onSuccess: (saved) => {
      showSuccessToast(
        `Guardaste el resultado de ${title}: ${saved.home_score} a ${saved.away_score}`,
      )
      onClose()
    },
    onError: handleError.bind(showErrorToast),
    onSettled: refresh,
  })

  const changeStatus = useMutation({
    mutationFn: async (target: GameStatus) =>
      (await GamesService.changeGameStatus({ path, body: { status: target } }))
        .data,
    onSuccess: (saved) => {
      showSuccessToast(`${title}: ${STATUS_LABELS[saved.status].toLowerCase()}`)
      onClose()
    },
    onError: handleError.bind(showErrorToast),
    onSettled: refresh,
  })

  const home = game?.home.label ?? "Local"
  const away = game?.away.label ?? "Visitante"
  const actions = game ? statusActions(game.status, isAdmin) : []
  const busy = save.isPending || changeStatus.isPending

  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg">
        <Form {...form}>
          <form
            noValidate
            onSubmit={form.handleSubmit((values) => save.mutate(values))}
            className="flex flex-col gap-4"
          >
            <DialogHeader>
              <DialogTitle>Resultado</DialogTitle>
              <DialogDescription>
                {title}
                {game && ` · ${STATUS_LABELS[game.status]}`}
              </DialogDescription>
            </DialogHeader>

            <FormField
              control={form.control}
              name="outcome"
              render={({ field }) => (
                <FormItem>
                  <FormLabel>Cómo terminó</FormLabel>
                  <Select value={field.value} onValueChange={field.onChange}>
                    <FormControl>
                      <SelectTrigger className="w-full">
                        <SelectValue />
                      </SelectTrigger>
                    </FormControl>
                    <SelectContent>
                      {(Object.keys(OUTCOME_LABELS) as Outcome[]).map((key) => (
                        <SelectItem key={key} value={key}>
                          {OUTCOME_LABELS[key]}
                        </SelectItem>
                      ))}
                    </SelectContent>
                  </Select>
                  <FormMessage />
                </FormItem>
              )}
            />

            {outcome !== "played" && (
              <FormField
                control={form.control}
                name="loser"
                render={({ field }) => (
                  <FormItem>
                    <FormLabel>
                      {outcome === "forfeit"
                        ? "Perdió por W.O."
                        : "Perdió por default"}
                    </FormLabel>
                    <Select value={field.value} onValueChange={field.onChange}>
                      <FormControl>
                        <SelectTrigger className="w-full">
                          <SelectValue placeholder="Elegí el equipo" />
                        </SelectTrigger>
                      </FormControl>
                      <SelectContent>
                        <SelectItem value="home">{home}</SelectItem>
                        <SelectItem value="away">{away}</SelectItem>
                      </SelectContent>
                    </Select>
                    <FormMessage />
                  </FormItem>
                )}
              />
            )}

            {outcome !== "forfeit" && (
              <>
                <div className="grid grid-cols-2 gap-3">
                  {(["home", "away"] as const).map((side) => (
                    <FormField
                      key={side}
                      control={form.control}
                      name={side}
                      render={({ field }) => (
                        <FormItem>
                          <FormLabel className="break-words">
                            {side === "home" ? home : away}
                          </FormLabel>
                          <FormControl>
                            <Input
                              {...field}
                              inputMode="numeric"
                              className="tabular"
                            />
                          </FormControl>
                          <FormMessage />
                        </FormItem>
                      )}
                    />
                  ))}
                </div>
                {outcome === "default_loss" && (
                  <p className="text-xs text-muted-foreground">
                    Los tantos de cuando se cortó. Si el ganador no iba arriba,
                    queda 2 a 0.
                  </p>
                )}
                <FormField
                  control={form.control}
                  name="withPeriods"
                  render={({ field }) => (
                    <FormItem className="flex items-center gap-2">
                      <FormControl>
                        <Checkbox
                          checked={field.value}
                          onCheckedChange={(checked) =>
                            field.onChange(checked === true)
                          }
                        />
                      </FormControl>
                      <FormLabel className="font-normal">
                        Cargar los parciales por cuarto
                      </FormLabel>
                    </FormItem>
                  )}
                />
                {withPeriods && (
                  <fieldset className="flex flex-col gap-2">
                    <legend className="sr-only">Parciales</legend>
                    {periods.fields.map((item, index) => {
                      const name =
                        index < periodCount
                          ? `Cuarto ${index + 1}`
                          : `Suplementario ${index - periodCount + 1}`
                      return (
                        <div
                          key={item.id}
                          className="grid grid-cols-[7rem_1fr_1fr] items-center gap-2"
                        >
                          <span className="text-sm text-muted-foreground">
                            {name}
                          </span>
                          {(["home", "away"] as const).map((side) => (
                            <FormField
                              key={side}
                              control={form.control}
                              name={`periods.${index}.${side}`}
                              render={({ field }) => (
                                <FormItem>
                                  <FormControl>
                                    <Input
                                      {...field}
                                      inputMode="numeric"
                                      aria-label={`${name}, ${side === "home" ? home : away}`}
                                      className="tabular"
                                    />
                                  </FormControl>
                                </FormItem>
                              )}
                            />
                          ))}
                        </div>
                      )
                    })}
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      className="self-start"
                      onClick={() => periods.append({ home: "", away: "" })}
                    >
                      <Plus aria-hidden />
                      Sumar suplementario
                    </Button>
                  </fieldset>
                )}
              </>
            )}

            <DialogFooter className="flex-wrap gap-2 sm:justify-between">
              <div className="flex flex-wrap gap-2">
                {actions.map((action) => (
                  <LoadingButton
                    key={action.target}
                    type="button"
                    variant="outline"
                    loading={
                      changeStatus.isPending &&
                      changeStatus.variables === action.target
                    }
                    disabled={busy}
                    onClick={() => changeStatus.mutate(action.target)}
                  >
                    {action.label}
                  </LoadingButton>
                ))}
              </div>
              <div className="flex gap-2">
                <DialogClose asChild>
                  <Button type="button" variant="ghost" disabled={busy}>
                    Cancelar
                  </Button>
                </DialogClose>
                <LoadingButton
                  type="submit"
                  loading={save.isPending}
                  disabled={busy}
                >
                  Guardar resultado
                </LoadingButton>
              </div>
            </DialogFooter>
          </form>
        </Form>
      </DialogContent>
    </Dialog>
  )
}

export default GameResultDialog
