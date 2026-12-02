import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link as RouterLink } from "@tanstack/react-router"
import { ShieldAlert } from "lucide-react"
import { useMemo } from "react"

import { DataTable } from "@/components/Common/DataTable"
import {
  getInvitationColumns,
  getMemberColumns,
  type MemberRow,
} from "@/components/Organization/columns"
import InviteMember from "@/components/Organization/InviteMember"
import {
  invitationsQueryOptions,
  membersQueryOptions,
} from "@/components/Organization/queries"
import { Button } from "@/components/ui/button"
import { Skeleton } from "@/components/ui/skeleton"
import useAuth from "@/hooks/useAuth"
import { organizationQueryOptions } from "@/hooks/useOrganizations"
import { canManageOrganization } from "@/lib/roles"

export const Route = createFileRoute("/_layout/$orgSlug/admin/miembros")({
  component: Members,
  head: () => ({
    meta: [
      {
        title: "Miembros · Basyss",
      },
    ],
  }),
})

function Members() {
  const { orgSlug } = Route.useParams()
  const { user } = useAuth()
  // El layout de la organización ya la cargó.
  const { data: organization } = useSuspenseQuery(
    organizationQueryOptions(orgSlug),
  )

  if (!canManageOrganization(organization.roles, user)) {
    // Sin el usuario todavía no se sabe si es administrador de la plataforma.
    if (!user) return <PendingTable />
    return <Forbidden orgSlug={orgSlug} />
  }

  return (
    <div className="flex flex-col gap-10">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Miembros</h1>
          <p className="text-muted-foreground">
            Quiénes forman parte de {organization.name} y con qué rol
          </p>
        </div>
        <InviteMember orgSlug={orgSlug} />
      </div>

      <section aria-labelledby="members-title" className="flex flex-col gap-2">
        <h2 id="members-title" className="text-lg font-semibold">
          Membresías
        </h2>
        <MembersTable orgSlug={orgSlug} currentUserId={user?.id} />
      </section>

      <section
        aria-labelledby="invitations-title"
        className="flex flex-col gap-2"
      >
        <h2 id="invitations-title" className="text-lg font-semibold">
          Invitaciones
        </h2>
        <InvitationsTable orgSlug={orgSlug} />
      </section>
    </div>
  )
}

function MembersTable({
  orgSlug,
  currentUserId,
}: {
  orgSlug: string
  currentUserId?: string
}) {
  const { data, isPending } = useQuery(membersQueryOptions(orgSlug))
  const columns = useMemo(() => getMemberColumns(orgSlug), [orgSlug])

  if (isPending) return <PendingTable />

  const rows: MemberRow[] = (data?.data ?? []).map((member) => ({
    ...member,
    isCurrentUser: member.user_id === currentUserId,
  }))
  return <DataTable columns={columns} data={rows} />
}

function InvitationsTable({ orgSlug }: { orgSlug: string }) {
  const { data, isPending } = useQuery(invitationsQueryOptions(orgSlug))
  const columns = useMemo(() => getInvitationColumns(orgSlug), [orgSlug])

  if (isPending) return <PendingTable />
  return <DataTable columns={columns} data={data?.data ?? []} />
}

function PendingTable() {
  return (
    <div className="flex flex-col gap-3" aria-busy="true">
      {Array.from({ length: 4 }).map((_, index) => (
        <Skeleton key={index} className="h-8 w-full" />
      ))}
    </div>
  )
}

function Forbidden({ orgSlug }: { orgSlug: string }) {
  return (
    <div className="flex flex-col items-center gap-4 py-16 text-center">
      <ShieldAlert className="size-10 text-muted-foreground" aria-hidden />
      <h1 className="text-2xl font-bold">No tenés acceso a esta sección</h1>
      <p className="max-w-md text-muted-foreground">
        Los miembros los gestiona el administrador de la organización.
      </p>
      <Button asChild>
        <RouterLink to="/$orgSlug/admin" params={{ orgSlug }}>
          Volver a la organización
        </RouterLink>
      </Button>
    </div>
  )
}
