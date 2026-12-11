import {
  Building2,
  CalendarRange,
  Contact,
  Layers,
  LayoutDashboard,
  MapPin,
  Shield,
  Trophy,
  Users,
} from "lucide-react"

import type { MyOrganization, UserPublic } from "@/client"
import { canReadPeople } from "@/lib/people"
import { canManageOrganization } from "@/lib/roles"
import type { Item } from "./Main"

/** Las pantallas de la organización que ve el usuario: el menú lateral y la búsqueda. */
export const organizationItems = (
  organization: MyOrganization,
  user: UserPublic | null | undefined,
): Item[] => [
  {
    icon: LayoutDashboard,
    title: "Inicio",
    path: `/${organization.slug}/admin`,
  },
  ...(canReadPeople(organization.roles, user)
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
  ...(canManageOrganization(organization.roles, user)
    ? [
        {
          icon: Users,
          title: "Miembros",
          path: `/${organization.slug}/admin/miembros`,
        },
        // El nombre y la ciudad (E13.1).
        {
          icon: Building2,
          title: "Datos",
          path: `/${organization.slug}/admin/datos`,
        },
      ]
    : []),
]
