import { Link } from "@tanstack/react-router"
import type { ReactNode } from "react"

import { cn } from "@/lib/utils"

/** El nombre de un jugador que lleva a su página en el torneo. Si ocultó su perfil de
 * carrera (E13.4) esa página no existe: el nombre va sin link. */
export function PlayerPageLink({
  orgSlug,
  tournamentId,
  personId,
  hidden,
  className,
  children,
}: {
  orgSlug: string
  tournamentId: string
  personId: string
  hidden?: boolean | null
  className?: string
  children: ReactNode
}) {
  if (hidden) return <span className={className}>{children}</span>
  return (
    <Link
      to="/$orgSlug/torneos/$tournamentId/jugadores/$personId"
      params={{ orgSlug, tournamentId, personId }}
      className={cn("hover:underline", className)}
    >
      {children}
    </Link>
  )
}
