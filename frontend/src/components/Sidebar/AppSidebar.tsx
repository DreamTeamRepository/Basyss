import {
  Building2,
  FilePen,
  Layers,
  LayoutGrid,
  ListChecks,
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
import { organizationItems } from "./items"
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
  {
    icon: Layers,
    title: "Categorías de ranking",
    path: "/plataforma/categorias-ranking",
  },
  { icon: Users, title: "Usuarios", path: "/admin" },
]

export function AppSidebar() {
  const { user: currentUser } = useAuth()
  const { organization } = useCurrentOrganization()

  const orgItems = organization
    ? organizationItems(organization, currentUser)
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
        {organization && <Main label="Organización" items={orgItems} />}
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
