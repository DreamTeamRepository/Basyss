import {
  Building2,
  CalendarRange,
  Contact,
  FilePen,
  Layers,
  LayoutDashboard,
  LayoutGrid,
  ListChecks,
  MapPin,
  Shield,
  Trophy,
  UserRound,
  Users,
} from "lucide-react"

import { SidebarAppearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
} from "@/components/ui/sidebar"
import useAuth from "@/hooks/useAuth"
import { useCurrentOrganization } from "@/hooks/useOrganizations"
import { canReadPeople } from "@/lib/people"
import { canManageOrganization } from "@/lib/roles"
import { type Item, Main } from "./Main"
import { OrgSwitcher } from "./OrgSwitcher"
import { User } from "./User"

const baseItems: Item[] = [
  { icon: LayoutGrid, title: "Tus organizaciones", path: "/inicio" },
]

const platformItems: Item[] = [
  { icon: Building2, title: "Organizaciones", path: "/plataforma" },
  { icon: UserRound, title: "Personas", path: "/plataforma/personas" },
  { icon: FilePen, title: "Correcciones", path: "/plataforma/correcciones" },
  { icon: ListChecks, title: "Planes", path: "/plataforma/planes" },
  { icon: Users, title: "Usuarios", path: "/admin" },
]

export function AppSidebar() {
  const { user: currentUser } = useAuth()
  const { organization } = useCurrentOrganization()

  const organizationItems: Item[] = organization
    ? [
        {
          icon: LayoutDashboard,
          title: "Inicio",
          path: `/${organization.slug}/admin`,
        },
        ...(canReadPeople(organization.roles, currentUser)
          ? [
              {
                icon: Contact,
                title: "Personas",
                path: `/${organization.slug}/admin/personas`,
                matchNested: true,
              },
            ]
          : []),
        // Lo ve cualquier miembro; solo el administrador lo gestiona.
        {
          icon: Trophy,
          title: "Torneos",
          path: `/${organization.slug}/admin/torneos`,
          matchNested: true,
        },
        // Los ve cualquier miembro; solo el administrador los gestiona.
        {
          icon: Shield,
          title: "Equipos",
          path: `/${organization.slug}/admin/equipos`,
        },
        // Las ve cualquier miembro; solo el administrador las gestiona.
        {
          icon: CalendarRange,
          title: "Temporadas",
          path: `/${organization.slug}/admin/temporadas`,
        },
        {
          icon: Layers,
          title: "Categorías",
          path: `/${organization.slug}/admin/categorias`,
        },
        {
          icon: MapPin,
          title: "Sedes",
          path: `/${organization.slug}/admin/sedes`,
        },
        ...(canManageOrganization(organization.roles, currentUser)
          ? [
              {
                icon: Users,
                title: "Miembros",
                path: `/${organization.slug}/admin/miembros`,
              },
            ]
          : []),
      ]
    : []

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader className="px-4 py-6 group-data-[collapsible=icon]:px-0 group-data-[collapsible=icon]:items-center">
        <Logo variant="responsive" />
      </SidebarHeader>
      <SidebarContent>
        <div className="px-2">
          <OrgSwitcher current={organization} />
        </div>
        {organization && (
          <Main label="Organización" items={organizationItems} />
        )}
        <Main label="General" items={baseItems} />
        {currentUser?.is_superuser && (
          <Main label="Plataforma" items={platformItems} />
        )}
      </SidebarContent>
      <SidebarFooter>
        <SidebarAppearance />
        <User user={currentUser} />
      </SidebarFooter>
    </Sidebar>
  )
}

export default AppSidebar
