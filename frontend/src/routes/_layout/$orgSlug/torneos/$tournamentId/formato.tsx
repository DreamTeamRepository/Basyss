import { createFileRoute } from "@tanstack/react-router"
import { Network } from "lucide-react"

import ComingSoon from "@/components/Tournaments/ComingSoon"

// TODO(E3.6, E3.8): reemplazar el lugar reservado por las fases y sus cuadros.
export const Route = createFileRoute(
  "/_layout/$orgSlug/torneos/$tournamentId/formato",
)({
  component: () => (
    <ComingSoon
      icon={Network}
      title="Formato"
      description="Acá vas a armar las fases del torneo y sus cuadros: todos contra todos o eliminación."
    />
  ),
  head: () => ({
    meta: [
      {
        title: "Formato · Torneo · BasquetApp",
      },
    ],
  }),
})
