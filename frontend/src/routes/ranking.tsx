import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router"
import { useEffect } from "react"
import { z } from "zod"

import type {
  RankingOptionCategory,
  RankingPublic,
  RankingZone,
  RankingZonePublic,
} from "@/client"
import { Logo } from "@/components/Common/Logo"
import {
  rankingOptionsQueryOptions,
  rankingQueryOptions,
} from "@/components/Public/queries"
import { Label } from "@/components/ui/label"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import { Skeleton } from "@/components/ui/skeleton"
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table"
import { cn } from "@/lib/utils"

/** Los filtros van en la URL para que el link se pueda compartir (y la vista previa
 * de WhatsApp los lea): `?categoria=<id>&ciudad=<código>` o `&provincia=<código>`. */
const searchSchema = z.object({
  categoria: z.string().optional().catch(undefined),
  ciudad: z.string().optional().catch(undefined),
  provincia: z.string().optional().catch(undefined),
})

type RankingSearch = z.infer<typeof searchSchema>

/** El ranking de jugadores (E13.3): por categoría de ranking, en una ciudad o una
 * provincia. Cruza organizaciones, así que vive en el primer nivel (`ranking` es un
 * slug reservado). */
export const Route = createFileRoute("/ranking")({
  component: RankingPage,
  validateSearch: searchSchema,
  head: () => ({ meta: [{ title: "Ranking de jugadores · Basyss" }] }),
})

const decimal = new Intl.NumberFormat("es-AR", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
})

const longDate = new Intl.DateTimeFormat("es-AR", {
  day: "numeric",
  month: "long",
  year: "numeric",
  timeZone: "UTC",
})

const dateOf = (value: string) =>
  longDate.format(new Date(`${value}T00:00:00Z`))

/** Los códigos de Georef de una localidad empiezan por los dos de su provincia. */
const provinceOf = (cityCode: string) => cityCode.slice(0, 2)

type Selection = {
  category: RankingOptionCategory
  zone: RankingZone
  code: string
}

/** Lo que se muestra: lo de la URL si existe; si no, la primera categoría y su
 * primera ciudad. */
function select(
  categories: RankingOptionCategory[],
  search: RankingSearch,
): Selection | null {
  const category =
    categories.find((c) => c.id === search.categoria) ?? categories[0]
  if (!category) return null
  if (search.provincia) {
    return { category, zone: "province", code: search.provincia }
  }
  const code = search.ciudad ?? category.cities[0]?.code
  if (code) return { category, zone: "city", code }
  return {
    category,
    zone: "province",
    code: category.provinces[0]?.code ?? "",
  }
}

const toSearch = ({ category, zone, code }: Selection): RankingSearch =>
  zone === "city"
    ? { categoria: category.id, ciudad: code }
    : { categoria: category.id, provincia: code }

function RankingPage() {
  const search = Route.useSearch()
  const navigate = useNavigate({ from: Route.fullPath })
  const options = useQuery(rankingOptionsQueryOptions())
  const selection = options.data
    ? select(options.data.categories, search)
    : null
  const go = (next: Selection) => navigate({ search: toSearch(next) })

  // Sin filtros (o con uno que ya no existe), la URL pasa a lo que se muestra, para
  // que el link que se copia sea el de esta página.
  const wanted = selection ? JSON.stringify(toSearch(selection)) : ""
  const current = JSON.stringify({
    categoria: search.categoria,
    ciudad: search.ciudad,
    provincia: search.provincia,
  })
  useEffect(() => {
    if (wanted && wanted !== current) {
      navigate({ search: JSON.parse(wanted) as RankingSearch, replace: true })
    }
  }, [wanted, current, navigate])

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="bg-ink text-ink-foreground">
        <div className="mx-auto flex max-w-3xl flex-col gap-4 px-4 pt-3 pb-6">
          <div className="flex items-center justify-between gap-4">
            <Logo variant="full" className="h-5" />
          </div>
          <h1 className="type-display mt-2 text-[clamp(2.5rem,10vw,4rem)] uppercase">
            Ranking
          </h1>
          <p className="max-w-[60ch] text-sm text-ink-muted">
            Los jugadores de cada categoría por valoración promedio en los
            últimos 12 meses, en su ciudad y en su provincia.
          </p>
        </div>
      </header>
      <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-4 px-4 py-6">
        {options.isPending ? (
          <Skeleton className="h-48 w-full" />
        ) : options.isError ? (
          <p className="text-muted-foreground">
            No pudimos cargar el ranking. Probá de nuevo en un rato.
          </p>
        ) : !selection ? (
          <div className="rounded-xl border bg-card p-6 text-center">
            <h2 className="font-semibold">Todavía no hay ranking</h2>
            <p className="text-sm text-muted-foreground">
              Aparece cuando las ligas cargan las planillas de sus partidos.
            </p>
          </div>
        ) : (
          <>
            <Filters
              categories={options.data.categories}
              selection={selection}
              onChange={(next) => go(next)}
            />
            <RankingResult selection={selection} />
          </>
        )}
      </main>
    </div>
  )
}

function Filters({
  categories,
  selection,
  onChange,
}: {
  categories: RankingOptionCategory[]
  selection: Selection
  onChange: (next: Selection) => void
}) {
  const { category, zone, code } = selection
  const zones = zone === "city" ? category.cities : category.provinces

  const changeCategory = (id: string) => {
    const next = categories.find((c) => c.id === id)
    if (!next) return
    const list = zone === "city" ? next.cities : next.provinces
    const keep = list.some((z) => z.code === code)
    onChange({
      category: next,
      zone,
      code: keep ? code : (list[0]?.code ?? ""),
    })
  }

  const changeZone = (kind: RankingZone) => {
    if (kind === zone) return
    // Se queda en el mismo lugar: de Villa María a Córdoba, y de vuelta.
    const code =
      kind === "province"
        ? (category.provinces.find((p) => p.code === provinceOf(selection.code))
            ?.code ?? category.provinces[0]?.code)
        : (category.cities.find((c) => provinceOf(c.code) === selection.code)
            ?.code ?? category.cities[0]?.code)
    onChange({ category, zone: kind, code: code ?? "" })
  }

  return (
    <section
      aria-label="Filtros del ranking"
      className="grid gap-3 rounded-xl border bg-card p-4 sm:grid-cols-[1fr_auto_1fr] sm:items-end"
    >
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="ranking-categoria">Categoría</Label>
        <Select value={category.id} onValueChange={changeCategory}>
          <SelectTrigger id="ranking-categoria" className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {categories.map((c) => (
              <SelectItem key={c.id} value={c.id}>
                {c.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <fieldset className="flex flex-col gap-1.5">
        <legend className="mb-1.5 text-sm leading-none font-medium">
          Zona
        </legend>
        <div className="inline-flex h-9 rounded-md border border-input p-0.5">
          {(
            [
              ["city", "Ciudad"],
              ["province", "Provincia"],
            ] as const
          ).map(([kind, label]) => (
            <button
              key={kind}
              type="button"
              aria-pressed={zone === kind}
              onClick={() => changeZone(kind)}
              disabled={
                (kind === "city" ? category.cities : category.provinces)
                  .length === 0
              }
              className={cn(
                "rounded-sm px-3 text-sm font-medium transition-colors duration-150 disabled:opacity-50",
                zone === kind
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {label}
            </button>
          ))}
        </div>
      </fieldset>
      <div className="flex flex-col gap-1.5">
        <Label htmlFor="ranking-zona">
          {zone === "city" ? "Ciudad" : "Provincia"}
        </Label>
        <Select
          value={code}
          onValueChange={(value) => onChange({ category, zone, code: value })}
        >
          <SelectTrigger id="ranking-zona" className="w-full">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {zones.map((z) => (
              <SelectItem key={z.code} value={z.code}>
                {zoneLabel(z)}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
    </section>
  )
}

const zoneLabel = (zone: RankingZonePublic) =>
  zone.kind === "city" && zone.province_name
    ? `${zone.name} · ${zone.province_name}`
    : zone.name

function RankingResult({ selection }: { selection: Selection }) {
  const { data, isPending, isError } = useQuery({
    ...rankingQueryOptions(
      selection.category.id,
      selection.zone,
      selection.code,
    ),
    enabled: Boolean(selection.code),
  })
  if (isPending) return <Skeleton className="h-64 w-full" />
  if (isError || !data) {
    return (
      <p className="text-muted-foreground">
        No encontramos ese ranking. Elegí otra categoría o zona.
      </p>
    )
  }
  return <RankingTable ranking={data} />
}

function RankingTable({ ranking }: { ranking: RankingPublic }) {
  const title = `${ranking.ranking_category.label} · ${ranking.zone.name}`
  return (
    <section aria-labelledby="ranking-titulo" className="flex flex-col gap-2">
      <h2
        id="ranking-titulo"
        className="flex flex-wrap items-baseline justify-between gap-x-3 font-semibold"
      >
        {title}
        <small className="text-xs font-medium text-muted-foreground">
          Desde el {dateOf(ranking.since)} · mínimo {ranking.min_games} partidos
        </small>
      </h2>
      {ranking.entries.length === 0 ? (
        <div className="rounded-xl border bg-card p-6 text-center">
          <p className="font-semibold">Todavía nadie llegó al mínimo</p>
          <p className="text-sm text-muted-foreground">
            Entran los jugadores con al menos {ranking.min_games} partidos con
            planilla en los últimos 12 meses.
          </p>
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border bg-card">
          <Table aria-label={`Ranking ${title}`}>
            <TableHeader>
              <TableRow>
                <TableHead className="w-12 text-right">#</TableHead>
                <TableHead>Jugador</TableHead>
                <TableHead className="text-right">
                  <abbr title="Partidos jugados" className="no-underline">
                    PJ
                  </abbr>
                </TableHead>
                <TableHead className="text-right">
                  <abbr title="Valoración promedio" className="no-underline">
                    VAL
                  </abbr>
                </TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {ranking.entries.map((entry) => (
                <TableRow key={entry.person_id}>
                  <TableCell className="text-right type-score text-lg">
                    {entry.position}
                  </TableCell>
                  <TableCell className="w-full max-w-0">
                    {entry.profile_link ? (
                      <Link
                        to="/j/$link"
                        params={{ link: entry.profile_link }}
                        className="block truncate font-semibold hover:underline"
                      >
                        {entry.name}
                      </Link>
                    ) : (
                      <span className="block truncate font-semibold">
                        {entry.name}
                      </span>
                    )}
                    <span className="block truncate text-xs text-muted-foreground">
                      {entry.team_name
                        ? `${entry.team_name} · ${entry.organization_name}`
                        : entry.organization_name}
                    </span>
                  </TableCell>
                  <TableCell className="text-right tabular">
                    {entry.games}
                  </TableCell>
                  <TableCell className="text-right type-score text-lg">
                    {decimal.format(entry.efficiency_average)}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </section>
  )
}
