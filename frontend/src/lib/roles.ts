import type { OrgRole, UserPublic } from "@/client"

/** Etiquetas de los roles de una membresía, con los términos del glosario. */
export const ROLE_LABELS: Record<OrgRole, string> = {
  org_admin: "Administrador",
  scorekeeper: "Planillero",
  delegate: "Delegado",
  coach: "Entrenador",
  referee: "Árbitro",
  player: "Jugador",
}

/** Los roles en el orden en que se muestran. */
export const ORG_ROLES = [
  "org_admin",
  "scorekeeper",
  "delegate",
  "coach",
  "referee",
  "player",
] as const satisfies readonly OrgRole[]

export const roleLabel = (role: OrgRole) => ROLE_LABELS[role]

/** Si puede administrar la organización: sus administradores y el de la plataforma. */
export const canManageOrganization = (
  roles: OrgRole[],
  user: UserPublic | null | undefined,
) => roles.includes("org_admin") || Boolean(user?.is_superuser)
