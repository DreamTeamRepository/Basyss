import { Link } from "@tanstack/react-router"
import { Check } from "lucide-react"

import type { HomeSetup } from "@/client"
import { cn } from "@/lib/utils"

type StepPath =
  | "/$orgSlug/admin/temporadas"
  | "/$orgSlug/admin/sedes"
  | "/$orgSlug/admin/equipos"
  | "/$orgSlug/admin/torneos"
  | "/$orgSlug/admin/miembros"

const STEPS: Array<{
  key: keyof HomeSetup
  title: string
  detail: string
  action: string
  to: StepPath
}> = [
  {
    key: "has_season",
    title: "Creá la temporada",
    detail: "El año o el período en que se juegan los torneos.",
    action: "Crear temporada",
    to: "/$orgSlug/admin/temporadas",
  },
  {
    key: "has_venues",
    title: "Sumá las sedes",
    detail: "Las canchas donde se juega, para programar los partidos.",
    action: "Sumar una sede",
    to: "/$orgSlug/admin/sedes",
  },
  {
    key: "has_teams",
    title: "Cargá los equipos",
    detail: "Con su nombre y un nombre corto para el marcador.",
    action: "Cargar un equipo",
    to: "/$orgSlug/admin/equipos",
  },
  {
    key: "has_tournament",
    title: "Armá el primer torneo",
    detail: "Su categoría, su reglamento y los equipos inscriptos.",
    action: "Crear torneo",
    to: "/$orgSlug/admin/torneos",
  },
  {
    key: "has_fixture",
    title: "Generá el fixture",
    detail: "Desde el formato del torneo: fases, cuadros y fechas.",
    action: "Generar el fixture",
    to: "/$orgSlug/admin/torneos",
  },
  {
    key: "has_members",
    title: "Invitá a quienes te ayudan",
    detail: "Planilleros, delegados y árbitros, cada uno con su rol.",
    action: "Invitar",
    to: "/$orgSlug/admin/miembros",
  },
]

/** Para una organización sin fixture todavía: los pasos para ponerla en marcha. */
export const SetupSteps = ({
  orgSlug,
  setup,
}: {
  orgSlug: string
  setup: HomeSetup
}) => {
  const done = STEPS.filter((step) => setup[step.key]).length
  const next = STEPS.find((step) => !setup[step.key])
  return (
    <section
      aria-labelledby="home-setup"
      className="flex max-w-2xl flex-col rounded-lg border bg-card"
    >
      <div className="flex items-center justify-between gap-3 px-4 pt-4 pb-3">
        <h2 id="home-setup" className="text-base font-semibold">
          Poné en marcha tu liga
        </h2>
        <span className="text-sm text-muted-foreground tabular">
          {done} de {STEPS.length}
        </span>
      </div>
      <div
        className="mx-4 mb-2 h-1.5 overflow-hidden rounded-full bg-muted"
        aria-hidden
      >
        <div
          className="h-full rounded-full bg-primary transition-[width] duration-500 motion-reduce:transition-none"
          style={{ width: `${(done / STEPS.length) * 100}%` }}
        />
      </div>
      <ol className="flex flex-col px-2 pb-2">
        {STEPS.map((step) => {
          const isDone = setup[step.key]
          const isNext = step === next
          return (
            <li
              key={step.key}
              className={cn(
                "flex items-center gap-3 rounded-md px-2 py-2.5",
                isNext && "bg-primary/8",
              )}
            >
              <span
                className={cn(
                  "flex size-6 shrink-0 items-center justify-center rounded-full border-2",
                  isDone
                    ? "border-win bg-win text-white dark:text-background"
                    : "border-border",
                )}
              >
                {isDone && <Check className="size-3.5" strokeWidth={3} />}
                <span className="sr-only">{isDone ? "Hecho:" : "Falta:"}</span>
              </span>
              <span className="flex min-w-0 flex-1 flex-col">
                <span
                  className={cn(
                    "text-sm font-semibold",
                    isDone && "font-normal text-muted-foreground line-through",
                  )}
                >
                  {step.title}
                </span>
                {isNext && (
                  <span className="text-xs text-muted-foreground">
                    {step.detail}
                  </span>
                )}
              </span>
              {isNext && (
                <Link
                  to={step.to}
                  params={{ orgSlug }}
                  className="inline-flex h-8 shrink-0 items-center rounded-md bg-primary px-3 text-sm font-medium text-primary-foreground hover:bg-primary/90 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
                >
                  {step.action}
                </Link>
              )}
            </li>
          )
        })}
      </ol>
    </section>
  )
}
