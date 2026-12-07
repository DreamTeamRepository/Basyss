import { Link as RouterLink } from "@tanstack/react-router"

/**
 * Las pestañas de la ficha de un torneo. Cada una es una ruta hija de
 * `torneos/$tournamentId/` (un archivo por pestaña), así cada tarea llena la suya sin
 * tocar las otras.
 */
const TABS = [
  {
    label: "Reglamento",
    to: "/$orgSlug/admin/torneos/$tournamentId/reglamento",
  },
  { label: "Equipos", to: "/$orgSlug/admin/torneos/$tournamentId/equipos" },
  { label: "Formato", to: "/$orgSlug/admin/torneos/$tournamentId/formato" },
  { label: "Fixture", to: "/$orgSlug/admin/torneos/$tournamentId/fixture" },
] as const

/** Solo para quien administra la organización. */
const MANAGER_TABS = [
  { label: "Sponsor", to: "/$orgSlug/admin/torneos/$tournamentId/sponsor" },
] as const

interface TournamentTabsProps {
  orgSlug: string
  tournamentId: string
  canManage?: boolean
}

const TournamentTabs = ({
  orgSlug,
  tournamentId,
  canManage = false,
}: TournamentTabsProps) => (
  <nav
    aria-label="Secciones del torneo"
    className="-mx-4 overflow-x-auto border-b px-4 md:mx-0 md:px-0"
  >
    <ul className="flex gap-1">
      {[...TABS, ...(canManage ? MANAGER_TABS : [])].map((tab) => (
        <li key={tab.to}>
          <RouterLink
            to={tab.to}
            params={{ orgSlug, tournamentId }}
            className="-mb-px inline-flex h-10 items-center border-b-2 border-transparent px-3 text-sm font-medium whitespace-nowrap text-muted-foreground transition-colors hover:text-foreground focus-visible:rounded-sm focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50 data-[status=active]:border-primary data-[status=active]:text-foreground"
          >
            {tab.label}
          </RouterLink>
        </li>
      ))}
    </ul>
  </nav>
)

export default TournamentTabs
