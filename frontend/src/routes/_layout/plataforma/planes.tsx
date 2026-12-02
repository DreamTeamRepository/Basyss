import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { useState } from "react"

import { type Feature, type PlanPublic, PlansService } from "@/client"
import {
  FEATURE_LABELS,
  plansKey,
  plansQueryOptions,
} from "@/components/Platform/queries"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { LoadingButton } from "@/components/ui/loading-button"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

export const Route = createFileRoute("/_layout/plataforma/planes")({
  component: Plans,
  head: () => ({ meta: [{ title: "Planes · Basyss" }] }),
})

const FEATURES = Object.keys(FEATURE_LABELS) as Feature[]

/** Un plan con sus funciones: lo que se tilda vale para todas sus organizaciones. */
function PlanCard({ plan }: { plan: PlanPublic }) {
  const [features, setFeatures] = useState<Feature[]>(plan.features)
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const mutation = useMutation({
    mutationFn: () =>
      PlansService.updatePlan({
        path: { code: plan.code },
        body: { features },
      }),
    onSuccess: () => showSuccessToast(`Guardaste el plan ${plan.name}`),
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: plansKey })
      queryClient.invalidateQueries({ queryKey: ["organizations"] })
    },
  })
  const changed =
    [...features].sort().join() !== [...plan.features].sort().join()
  return (
    <section
      aria-label={plan.name}
      className="flex flex-col gap-3 rounded-lg border p-4"
    >
      <h2 className="font-semibold">
        {plan.name}{" "}
        <span className="text-sm font-normal text-muted-foreground">
          {plan.code}
        </span>
      </h2>
      <ul className="flex flex-col gap-2">
        {FEATURES.map((feature) => (
          <li key={feature} className="flex items-center gap-2 text-sm">
            <Checkbox
              id={`${plan.code}-${feature}`}
              checked={features.includes(feature)}
              onCheckedChange={(checked) =>
                setFeatures((current) =>
                  checked === true
                    ? [...current, feature]
                    : current.filter((f) => f !== feature),
                )
              }
            />
            <Label htmlFor={`${plan.code}-${feature}`}>
              {FEATURE_LABELS[feature]}
            </Label>
          </li>
        ))}
      </ul>
      <LoadingButton
        className="self-start"
        size="sm"
        disabled={!changed}
        loading={mutation.isPending}
        onClick={() => mutation.mutate()}
      >
        Guardar {plan.name}
      </LoadingButton>
    </section>
  )
}

function AddPlan() {
  const [name, setName] = useState("")
  const [code, setCode] = useState("")
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const mutation = useMutation({
    mutationFn: () => PlansService.createPlan({ body: { code, name } }),
    onSuccess: () => {
      showSuccessToast(`Creaste el plan ${name}`)
      setName("")
      setCode("")
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => queryClient.invalidateQueries({ queryKey: plansKey }),
  })
  return (
    <form
      className="flex flex-wrap items-end gap-3"
      onSubmit={(e) => {
        e.preventDefault()
        mutation.mutate()
      }}
    >
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="plan-name">Nombre</Label>
        <Input
          id="plan-name"
          value={name}
          onChange={(e) => setName(e.target.value)}
          required
        />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="plan-code">Código</Label>
        <Input
          id="plan-code"
          value={code}
          placeholder="basico"
          onChange={(e) => setCode(e.target.value.toLowerCase())}
          required
        />
      </div>
      <LoadingButton type="submit" loading={mutation.isPending}>
        Crear plan
      </LoadingButton>
    </form>
  )
}

function Plans() {
  const { data, isPending } = useQuery(plansQueryOptions())
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Planes</h1>
        <p className="text-muted-foreground">
          Qué funciones incluye cada plan. Una organización sin la función no la
          ve; el plan de cada una se elige en Organizaciones.
        </p>
      </div>
      <AddPlan />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {isPending
          ? [1, 2].map((n) => <Skeleton key={n} className="h-48" />)
          : data?.data.map((plan) => (
              <PlanCard
                key={`${plan.code}-${plan.features.join()}`}
                plan={plan}
              />
            ))}
      </div>
    </div>
  )
}
