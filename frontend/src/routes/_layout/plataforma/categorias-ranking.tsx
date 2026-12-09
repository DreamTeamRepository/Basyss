import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { useState } from "react"

import {
  type CategoryGender,
  type RankingCategoryPublic,
  RankingService,
} from "@/client"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import useCustomToast from "@/hooks/useCustomToast"
import { CATEGORY_GENDER_LABELS, MAX_AGE } from "@/lib/competition"
import {
  RANKING_GENDERS,
  rankingCategoriesKey,
  rankingCategoriesQueryOptions,
  rankingCategoryLabel,
} from "@/lib/ranking"
import { handleError } from "@/utils"

export const Route = createFileRoute("/_layout/plataforma/categorias-ranking")({
  component: RankingCategories,
  head: () => ({ meta: [{ title: "Categorías de ranking · Basyss" }] }),
})

const toAge = (value: string) => (value.trim() ? Number(value) : null)
const isAge = (value: string) =>
  !value.trim() ||
  (/^\d+$/.test(value.trim()) && Number(value) >= 1 && Number(value) <= MAX_AGE)

/** Una categoría del catálogo: su nombre y su edad mínima se cambian acá. */
function RankingCategoryRow({ category }: { category: RankingCategoryPublic }) {
  const [name, setName] = useState(category.name)
  const [minAge, setMinAge] = useState(category.min_age?.toString() ?? "")
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const label = rankingCategoryLabel(category)
  const mutation = useMutation({
    mutationFn: () =>
      RankingService.updateRankingCategory({
        path: { ranking_category_id: category.id },
        body: { name: name.trim(), min_age: toAge(minAge) },
      }),
    onSuccess: () => showSuccessToast(`Guardaste ${label}`),
    onError: handleError.bind(showErrorToast),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: rankingCategoriesKey }),
  })
  const changed =
    name.trim() !== category.name ||
    toAge(minAge) !== (category.min_age ?? null)
  return (
    <li>
      <form
        aria-label={label}
        className="flex flex-wrap items-end gap-3"
        onSubmit={(event) => {
          event.preventDefault()
          mutation.mutate()
        }}
      >
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`name-${category.id}`}>Nombre</Label>
          <Input
            id={`name-${category.id}`}
            value={name}
            onChange={(event) => setName(event.target.value)}
            maxLength={100}
            required
          />
        </div>
        <div className="flex flex-col gap-1.5">
          <Label htmlFor={`age-${category.id}`}>Edad mínima</Label>
          <Input
            id={`age-${category.id}`}
            className="w-28"
            inputMode="numeric"
            value={minAge}
            placeholder="Sin edad"
            onChange={(event) => setMinAge(event.target.value)}
          />
        </div>
        <LoadingButton
          type="submit"
          size="sm"
          variant="outline"
          aria-label={`Guardar ${label}`}
          disabled={!changed || !name.trim() || !isAge(minAge)}
          loading={mutation.isPending}
        >
          Guardar
        </LoadingButton>
      </form>
    </li>
  )
}

function AddRankingCategory() {
  const [name, setName] = useState("")
  const [gender, setGender] = useState<CategoryGender | "">("")
  const [minAge, setMinAge] = useState("")
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const mutation = useMutation({
    mutationFn: async () =>
      (
        await RankingService.createRankingCategory({
          body: {
            name: name.trim(),
            gender: gender as CategoryGender,
            min_age: toAge(minAge),
          },
        })
      ).data,
    onSuccess: (created) => {
      showSuccessToast(`Sumaste ${rankingCategoryLabel(created)}`)
      setName("")
      setGender("")
      setMinAge("")
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () =>
      queryClient.invalidateQueries({ queryKey: rankingCategoriesKey }),
  })
  return (
    <form
      aria-label="Nueva categoría de ranking"
      className="flex flex-wrap items-end gap-3 rounded-lg border p-4"
      onSubmit={(event) => {
        event.preventDefault()
        mutation.mutate()
      }}
    >
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="ranking-name">Nombre</Label>
        <Input
          id="ranking-name"
          value={name}
          placeholder="Maxi +45"
          onChange={(event) => setName(event.target.value)}
          maxLength={100}
          required
        />
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="ranking-gender">Rama</Label>
        <Select
          value={gender}
          onValueChange={(value) => setGender(value as CategoryGender)}
        >
          <SelectTrigger id="ranking-gender" className="w-40">
            <SelectValue placeholder="Elegí una" />
          </SelectTrigger>
          <SelectContent>
            {RANKING_GENDERS.map((g) => (
              <SelectItem key={g} value={g}>
                {CATEGORY_GENDER_LABELS[g]}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="ranking-age">Edad mínima</Label>
        <Input
          id="ranking-age"
          className="w-28"
          inputMode="numeric"
          value={minAge}
          placeholder="Sin edad"
          onChange={(event) => setMinAge(event.target.value)}
        />
      </div>
      <LoadingButton
        type="submit"
        disabled={!name.trim() || !gender || !isAge(minAge)}
        loading={mutation.isPending}
      >
        Sumar categoría
      </LoadingButton>
    </form>
  )
}

function RankingCategories() {
  const { data, isPending } = useQuery(rankingCategoriesQueryOptions())
  return (
    <div className="flex flex-col gap-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">
          Categorías de ranking
        </h1>
        <p className="max-w-2xl text-muted-foreground">
          El catálogo con el que se comparan los jugadores de distintas
          organizaciones. Cada organización asocia sus categorías a una de estas
          o a ninguna; las mixtas no rankean. Libre no tiene edad mínima.
        </p>
      </div>
      <AddRankingCategory />
      {isPending ? (
        <Skeleton className="h-40 w-full" />
      ) : (
        RANKING_GENDERS.map((gender) => (
          <section
            key={gender}
            aria-labelledby={`ranking-${gender}`}
            className="flex flex-col gap-3"
          >
            <h2 id={`ranking-${gender}`} className="text-lg font-semibold">
              {CATEGORY_GENDER_LABELS[gender]}
            </h2>
            <ul className="flex flex-col gap-3">
              {(data ?? [])
                .filter((c) => c.gender === gender)
                .map((c) => (
                  <RankingCategoryRow key={c.id} category={c} />
                ))}
            </ul>
          </section>
        ))
      )}
    </div>
  )
}
