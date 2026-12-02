import { useQuery } from "@tanstack/react-query"

import type { TeamPublic } from "@/client"
import { invitationsQueryOptions } from "@/components/Organization/queries"
import { delegateName, pendingDelegateInvitations } from "./queries"

/**
 * Los delegados de un equipo en la tabla. Al administrador le muestra además las
 * invitaciones pendientes a delegado de ese equipo.
 */
const TeamDelegatesCell = ({
  orgSlug,
  team,
  canManage,
}: {
  orgSlug: string
  team: TeamPublic
  canManage: boolean
}) => {
  const invitations = useQuery({
    ...invitationsQueryOptions(orgSlug),
    enabled: canManage,
  })
  const pending = pendingDelegateInvitations(invitations.data?.data, team.id)

  return (
    <div className="flex min-w-0 flex-col">
      {team.delegates.length > 0 ? (
        <span>{team.delegates.map(delegateName).join(", ")}</span>
      ) : (
        pending.length === 0 && (
          <span className="text-muted-foreground">Sin delegados</span>
        )
      )}
      {pending.map((invitation) => (
        <span key={invitation.id} className="text-xs text-muted-foreground">
          Invitación pendiente
          {/* En el celular (lista apilada) el email no entra: se ve en el diálogo. */}
          <span className="max-md:hidden"> · {invitation.email}</span>
        </span>
      ))}
    </div>
  )
}

export default TeamDelegatesCell
