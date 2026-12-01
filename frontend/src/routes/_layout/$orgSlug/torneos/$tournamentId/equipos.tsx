import { createFileRoute } from "@tanstack/react-router"
import { Shield } from "lucide-react"

import ComingSoon from "@/components/Tournaments/ComingSoon"

// TODO(E3.4, E3.5): reemplazar el lugar reservado por los equipos inscriptos y sus planteles.
export const Route = createFileRoute(
  "/_layout/$orgSlug/torneos/$tournamentId/equipos",
)({
  component: () => (
    <ComingSoon
      icon={Shield}
      title="Equipos"
      description="Acá vas a inscribir los equipos del torneo y ver sus planteles."
    />
  ),
  head: () => ({
    meta: [
      {
        title: "Equipos · Torneo · BasquetApp",
      },
    ],
  }),
})
