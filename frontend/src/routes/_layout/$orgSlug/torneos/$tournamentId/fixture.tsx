import { createFileRoute } from "@tanstack/react-router"
import { CalendarDays } from "lucide-react"

import ComingSoon from "@/components/Tournaments/ComingSoon"

// TODO(E3.7, E3.9): reemplazar el lugar reservado por el fixture y la programación.
export const Route = createFileRoute(
  "/_layout/$orgSlug/torneos/$tournamentId/fixture",
)({
  component: () => (
    <ComingSoon
      icon={CalendarDays}
      title="Fixture"
      description="Acá vas a ver los partidos del torneo por fecha y por cuadro, y programarlos."
    />
  ),
  head: () => ({
    meta: [
      {
        title: "Fixture · Torneo · BasquetApp",
      },
    ],
  }),
})
