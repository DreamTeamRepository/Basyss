import { createFileRoute, redirect } from "@tanstack/react-router"

/** La ficha del torneo abre en la pestaña Reglamento. */
export const Route = createFileRoute(
  "/_layout/$orgSlug/admin/torneos/$tournamentId/",
)({
  beforeLoad: ({ params }) => {
    throw redirect({
      to: "/$orgSlug/admin/torneos/$tournamentId/reglamento",
      params,
      replace: true,
    })
  },
})
