import { useQuery } from "@tanstack/react-query"
import { Link as RouterLink } from "@tanstack/react-router"
import { Check, ChevronsUpDown, Trophy } from "lucide-react"

import type { MyOrganization } from "@/client"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import {
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar"
import { myOrganizationsQueryOptions } from "@/hooks/useOrganizations"

interface OrgSwitcherProps {
  /** La organización de la ruta actual, si hay una. */
  current?: MyOrganization
}

/** Muestra la organización actual y permite pasar a otra. */
export function OrgSwitcher({ current }: OrgSwitcherProps) {
  const { isMobile, setOpenMobile } = useSidebar()
  const { data: organizations = [] } = useQuery(myOrganizationsQueryOptions())

  if (!current && organizations.length === 0) return null

  const title = current?.name ?? "Elegí una organización"

  return (
    <SidebarMenu>
      <SidebarMenuItem>
        <DropdownMenu>
          <DropdownMenuTrigger asChild>
            <SidebarMenuButton
              size="lg"
              tooltip={title}
              aria-label={
                current
                  ? `Organización: ${current.name}. Cambiar de organización`
                  : "Elegir una organización"
              }
              className="data-[state=open]:bg-sidebar-accent data-[state=open]:text-sidebar-accent-foreground"
            >
              <div className="flex aspect-square size-8 items-center justify-center rounded-lg bg-sidebar-primary text-sidebar-primary-foreground">
                <Trophy className="size-4" />
              </div>
              <div className="grid flex-1 text-left text-sm leading-tight">
                <span className="truncate font-medium">{title}</span>
                {current && (
                  <span className="truncate text-xs text-muted-foreground">
                    /{current.slug}
                  </span>
                )}
              </div>
              <ChevronsUpDown className="ml-auto size-4 text-muted-foreground" />
            </SidebarMenuButton>
          </DropdownMenuTrigger>
          <DropdownMenuContent
            className="w-(--radix-dropdown-menu-trigger-width) min-w-56 rounded-lg"
            side={isMobile ? "bottom" : "right"}
            align="start"
            sideOffset={4}
          >
            <DropdownMenuLabel className="text-xs text-muted-foreground">
              Tus organizaciones
            </DropdownMenuLabel>
            {organizations.map((organization) => (
              <DropdownMenuItem key={organization.id} asChild>
                <RouterLink
                  to="/$orgSlug/admin"
                  params={{ orgSlug: organization.slug }}
                  onClick={() => isMobile && setOpenMobile(false)}
                >
                  <span className="truncate">{organization.name}</span>
                  {organization.slug === current?.slug && (
                    <Check className="ml-auto" aria-label="Actual" />
                  )}
                </RouterLink>
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      </SidebarMenuItem>
    </SidebarMenu>
  )
}
