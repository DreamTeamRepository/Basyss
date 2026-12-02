import { zodResolver } from "@hookform/resolvers/zod"
import {
  useMutation,
  useQueryClient,
  useSuspenseQuery,
} from "@tanstack/react-query"
import { Pencil, RotateCcw } from "lucide-react"
import { useState } from "react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import {
  type RulesetOverrides,
  type TournamentDetail,
  TournamentsService,
} from "@/client"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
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
import {
  formatRule,
  RULE_GROUPS,
  RULES,
  type Rule,
  type RuleKey,
} from "@/lib/ruleset"
import { handleError } from "@/utils"
import {
  tournamentKey,
  tournamentQueryOptions,
  tournamentsKey,
} from "./queries"

type FormData = Record<RuleKey, string>

const isWhole = (value: string) => /^\d+$/.test(value.trim())

const ruleField = (rule: Rule) =>
  z
    .string()
    .refine(
      (value) =>
        isWhole(value) &&
        Number(value) >= rule.min &&
        Number(value) <= rule.max,
      { message: `Tiene que ser un número de ${rule.min} a ${rule.max}` },
    )

const formSchema = z
  .object(
    Object.fromEntries(RULES.map((rule) => [rule.key, ruleField(rule)])) as {
      [key in RuleKey]: ReturnType<typeof ruleField>
    },
  )
  .superRefine((data, ctx) => {
    const win = Number(data.points_win)
    const loss = Number(data.points_loss)
    const forfeit = Number(data.points_forfeit)
    if (win <= loss) {
      ctx.addIssue({
        code: "custom",
        path: ["points_win"],
        message: "Un partido ganado tiene que dar más puntos que uno perdido",
      })
    }
    if (forfeit > loss) {
      ctx.addIssue({
        code: "custom",
        path: ["points_forfeit"],
        message: "Perder por W.O. no puede dar más puntos que perder jugando",
      })
    }
  })

const toForm = (tournament: TournamentDetail): FormData =>
  Object.fromEntries(
    RULES.map((rule) => [
      rule.key,
      String(tournament.effective_ruleset[rule.key]),
    ]),
  ) as FormData

interface RulesetTabProps {
  orgSlug: string
  tournamentId: string
  canManage: boolean
}

/**
 * El reglamento efectivo del torneo, agrupado, con lo que difiere de FIBA marcado. El
 * administrador lo edita y puede volver cada regla al valor FIBA.
 */
const RulesetTab = ({ orgSlug, tournamentId, canManage }: RulesetTabProps) => {
  // La ficha del torneo ya lo cargó.
  const { data: tournament } = useSuspenseQuery(
    tournamentQueryOptions(orgSlug, tournamentId),
  )
  const [editing, setEditing] = useState(false)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const form = useForm<FormData>({
    resolver: zodResolver(formSchema),
    mode: "onSubmit",
    criteriaMode: "all",
    defaultValues: toForm(tournament),
  })

  const mutation = useMutation({
    mutationFn: async (ruleset: RulesetOverrides) =>
      (
        await TournamentsService.updateTournament({
          path: { org_slug: orgSlug, tournament_id: tournamentId },
          body: { ruleset },
        })
      ).data,
    onSuccess: (saved) => {
      queryClient.setQueryData(tournamentKey(orgSlug, tournamentId), saved)
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: tournamentsKey(orgSlug) })
    },
  })

  const fiba = tournament.fiba_ruleset
  const effective = tournament.effective_ruleset
  const changed = new Set(tournament.differs_from_fiba)

  const startEditing = () => {
    form.reset(toForm(tournament))
    setEditing(true)
  }

  const onSubmit = (data: FormData) => {
    // Se manda todo: lo que queda igual a FIBA deja de ser un cambio.
    const ruleset = Object.fromEntries(
      RULES.map((rule) => [rule.key, Number(data[rule.key])]),
    ) as RulesetOverrides
    mutation.mutate(ruleset, {
      onSuccess: () => {
        showSuccessToast("Guardaste el reglamento")
        setEditing(false)
      },
    })
  }

  const resetToFiba = (rule: Rule) => {
    mutation.mutate(
      { [rule.key]: null },
      {
        onSuccess: () =>
          showSuccessToast(
            `${rule.label}: volvió al valor FIBA (${formatRule(rule, fiba[rule.key])})`,
          ),
      },
    )
  }

  const header = (
    <div className="flex flex-wrap items-center justify-between gap-3">
      <p className="max-w-prose text-sm text-muted-foreground">
        Parte del reglamento FIBA y solo cambia lo que el torneo decide.
        {changed.size === 0 && " Este torneo no cambia nada."}
      </p>
      {canManage && !editing && (
        <Button variant="outline" size="sm" onClick={startEditing}>
          <Pencil aria-hidden />
          Editar reglamento
        </Button>
      )}
    </div>
  )

  if (editing) {
    return (
      <div className="flex max-w-3xl flex-col gap-6">
        {header}
        <Form {...form}>
          <form
            noValidate
            onSubmit={form.handleSubmit(onSubmit)}
            className="flex flex-col gap-6"
          >
            {RULE_GROUPS.map((group) => (
              <fieldset key={group.id} className="flex flex-col gap-2">
                <legend className="mb-2 font-semibold">{group.title}</legend>
                <div className="divide-y rounded-lg border bg-card">
                  {group.rules.map((rule) => (
                    <FormField
                      key={rule.key}
                      control={form.control}
                      name={rule.key}
                      render={({ field }) => {
                        const isFiba =
                          field.value.trim() === String(fiba[rule.key])
                        return (
                          <FormItem className="grid gap-x-4 gap-y-2 px-4 py-3 sm:grid-cols-[1fr_auto] sm:items-center">
                            <div className="flex flex-col gap-0.5">
                              <FormLabel>{rule.label}</FormLabel>
                              <p className="text-xs text-muted-foreground">
                                FIBA: {formatRule(rule, fiba[rule.key])}
                              </p>
                            </div>
                            <div className="flex flex-wrap items-center gap-2 sm:justify-end">
                              <div className="flex items-center gap-2">
                                <FormControl>
                                  <Input
                                    type="text"
                                    inputMode="numeric"
                                    autoComplete="off"
                                    className="h-11 w-20 text-right tabular sm:h-9"
                                    {...field}
                                  />
                                </FormControl>
                                {/* Con o sin unidad, los campos quedan alineados. */}
                                <span className="w-7 text-sm text-muted-foreground">
                                  {rule.unit}
                                </span>
                              </div>
                              <Button
                                type="button"
                                variant="ghost"
                                size="sm"
                                // Solo aparece si la regla difiere de FIBA; el lugar queda
                                // para que no se muevan los campos.
                                className={
                                  isFiba ? "invisible max-sm:hidden" : undefined
                                }
                                disabled={isFiba}
                                aria-label={`Volver al valor FIBA: ${rule.label}`}
                                onClick={() =>
                                  form.setValue(
                                    rule.key,
                                    String(fiba[rule.key]),
                                    { shouldDirty: true },
                                  )
                                }
                              >
                                <RotateCcw aria-hidden />
                                Volver al valor FIBA
                              </Button>
                            </div>
                            <FormMessage className="sm:col-span-2 sm:text-right" />
                          </FormItem>
                        )
                      }}
                    />
                  ))}
                </div>
              </fieldset>
            ))}
            <div className="flex flex-wrap justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={mutation.isPending}
                onClick={() => setEditing(false)}
              >
                Cancelar
              </Button>
              <LoadingButton type="submit" loading={mutation.isPending}>
                Guardar
              </LoadingButton>
            </div>
          </form>
        </Form>
      </div>
    )
  }

  return (
    <div className="flex max-w-3xl flex-col gap-6">
      {header}
      <div className="flex flex-col gap-6">
        {RULE_GROUPS.map((group) => (
          <section
            key={group.id}
            aria-labelledby={`ruleset-${group.id}`}
            className="flex flex-col gap-2"
          >
            <h2 id={`ruleset-${group.id}`} className="font-semibold">
              {group.title}
            </h2>
            <dl className="divide-y rounded-lg border bg-card">
              {group.rules.map((rule) => {
                const value = effective[rule.key]
                const isChanged = changed.has(rule.key)
                return (
                  <div
                    key={rule.key}
                    data-testid={`rule-${rule.key}`}
                    className="grid grid-cols-[1fr_auto] items-start gap-x-4 gap-y-1.5 px-4 py-3"
                  >
                    <dt className="flex flex-col gap-0.5">
                      <span className="text-sm font-medium">{rule.label}</span>
                      {rule.hint && (
                        <span className="text-xs text-muted-foreground">
                          {rule.hint}
                        </span>
                      )}
                    </dt>
                    {/* Los valores, en una columna a la derecha, para leerlos de un vistazo. */}
                    <dd className="text-right text-base font-semibold tabular">
                      {formatRule(rule, value)}
                    </dd>
                    {isChanged && (
                      <dd className="col-span-2 flex flex-wrap items-center gap-x-2 gap-y-1">
                        <Badge>Distinto de FIBA</Badge>
                        <span className="text-xs text-muted-foreground">
                          FIBA: {formatRule(rule, fiba[rule.key])}
                        </span>
                        {canManage && (
                          <Button
                            variant="ghost"
                            size="sm"
                            className="h-7"
                            disabled={mutation.isPending}
                            aria-label={`Volver al valor FIBA: ${rule.label}`}
                            onClick={() => resetToFiba(rule)}
                          >
                            <RotateCcw aria-hidden />
                            Volver al valor FIBA
                          </Button>
                        )}
                      </dd>
                    )}
                  </div>
                )
              })}
            </dl>
          </section>
        ))}
      </div>
    </div>
  )
}

export default RulesetTab
