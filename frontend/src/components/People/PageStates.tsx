import { Link as RouterLink } from "@tanstack/react-router"
import { ShieldAlert } from "lucide-react"

import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"

export const PendingRows = ({ rows = 4 }: { rows?: number }) => (
  <div className="flex flex-col gap-3" aria-busy="true">
    <span className="sr-only">Cargando…</span>
    {Array.from({ length: rows }).map((_, index) => (
      <Skeleton key={index} className="h-8 w-full" />
    ))}
  </div>
)

export const PeopleForbidden = ({ orgSlug }: { orgSlug: string }) => (
  <div className="flex flex-col items-center gap-4 py-16 text-center">
    <ShieldAlert className="size-10 text-muted-foreground" aria-hidden />
    <h1 className="text-2xl font-bold">No tenés acceso a esta sección</h1>
    <p className="max-w-md text-muted-foreground">
      Las personas de la organización las ven el administrador, los delegados,
      los planilleros, los entrenadores y los árbitros.
    </p>
    <Button asChild>
      <RouterLink to="/$orgSlug/admin" params={{ orgSlug }}>
        Volver a la organización
      </RouterLink>
    </Button>
  </div>
)
