import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, Link as RouterLink } from "@tanstack/react-router"
import { ArrowLeft, UserRoundCheck, UserRoundX } from "lucide-react"

import ErrorComponent from "@/components/Common/ErrorComponent"
import ClaimInvitation from "@/components/People/ClaimInvitation"
import ConsentSection from "@/components/People/ConsentSection"
import {
  ConsentAlert,
  MinorBadge,
  RoleBadges,
} from "@/components/People/columns"
import IdentitySection from "@/components/People/IdentitySection"
import { PendingRows, PeopleForbidden } from "@/components/People/PageStates"
import PersonAvatar from "@/components/People/PersonAvatar"
import PersonPhotoActions from "@/components/People/PersonPhoto"
import { personQueryOptions } from "@/components/People/queries"
import RemovePerson from "@/components/People/RemovePerson"
import RolesContactSection from "@/components/People/RolesContactSection"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import useAuth from "@/hooks/useAuth"
import { isNotFound, organizationQueryOptions } from "@/hooks/useOrganizations"
import { canManagePeople, canReadPeople, fullName } from "@/lib/people"
import { canManageOrganization } from "@/lib/roles"

export const Route = createFileRoute(
  "/_layout/$orgSlug/admin/personas/$personId",
)({
  component: PersonDetail,
  head: () => ({
    meta: [
      {
        title: "Persona · Basyss",
      },
    ],
  }),
})

function BackLink({ orgSlug }: { orgSlug: string }) {
  return (
    <Button variant="ghost" size="sm" className="-ml-3 w-fit" asChild>
      <RouterLink to="/$orgSlug/admin/personas" params={{ orgSlug }}>
        <ArrowLeft aria-hidden />
        Personas
      </RouterLink>
    </Button>
  )
}

function PersonDetail() {
  const { orgSlug, personId } = Route.useParams()
  const { user } = useAuth()
  // El layout de la organización ya la cargó.
  const { data: organization } = useSuspenseQuery(
    organizationQueryOptions(orgSlug),
  )
  const canRead = canReadPeople(organization.roles, user)
  const { data: person, error } = useQuery({
    ...personQueryOptions(orgSlug, personId),
    enabled: canRead,
  })

  if (!canRead) {
    if (!user) return <PendingRows />
    return <PeopleForbidden orgSlug={orgSlug} />
  }

  if (error) {
    if (!isNotFound(error)) return <ErrorComponent />
    return (
      <div className="flex flex-col gap-4">
        <BackLink orgSlug={orgSlug} />
        <h1 className="text-2xl font-bold">
          Esa persona no está en la organización
        </h1>
        <p className="text-muted-foreground">
          Puede que la hayan quitado. Buscala en la lista de personas.
        </p>
      </div>
    )
  }

  if (!person) return <PendingRows rows={6} />

  const canManage = canManagePeople(organization.roles, user)
  const isAdmin = canManageOrganization(organization.roles, user)

  return (
    <div className="flex flex-col gap-6">
      <BackLink orgSlug={orgSlug} />

      <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
        <PersonAvatar
          person={person}
          decorative={false}
          className="size-24 text-2xl"
        />
        <div className="flex flex-col gap-3">
          <div className="flex flex-col gap-2">
            <h1 className="text-2xl font-bold tracking-tight">
              {fullName(person)}
            </h1>
            <div className="flex flex-wrap items-center gap-1.5">
              <RoleBadges roles={person.roles} />
              {person.is_minor && <MinorBadge />}
              {person.needs_consent && <ConsentAlert />}
              {person.claimed && (
                <Badge variant="outline">
                  <UserRoundCheck aria-hidden />
                  Reclamó su perfil
                </Badge>
              )}
            </div>
          </div>
          {canManage && (
            <PersonPhotoActions orgSlug={orgSlug} person={person} />
          )}
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-2">
        <IdentitySection
          orgSlug={orgSlug}
          person={person}
          canManage={canManage}
        />
        <RolesContactSection
          orgSlug={orgSlug}
          person={person}
          canManage={canManage}
        />
        {person.is_minor && (
          <ConsentSection
            orgSlug={orgSlug}
            person={person}
            canManage={canManage}
          />
        )}
        {isAdmin && !person.claimed && (
          <Card>
            <CardHeader>
              <CardTitle>
                <h2>Su cuenta</h2>
              </CardTitle>
              <CardDescription>
                Todavía no reclamó su perfil. Con una invitación vincula su
                cuenta y puede corregir sus propios datos.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <ClaimInvitation orgSlug={orgSlug} person={person} />
            </CardContent>
          </Card>
        )}
      </div>

      {canManage && (
        <section
          aria-labelledby="remove-person-title"
          className="flex flex-col gap-3 rounded-lg border border-destructive/40 p-6"
        >
          <h2
            id="remove-person-title"
            className="flex items-center gap-2 font-semibold"
          >
            <UserRoundX className="size-4" aria-hidden />
            Quitar de la organización
          </h2>
          <p className="text-sm text-muted-foreground">
            Deja de figurar en {organization.name}. La persona sigue existiendo
            en la plataforma y en las otras organizaciones donde esté.
          </p>
          <RemovePerson
            orgSlug={orgSlug}
            organizationName={organization.name}
            person={person}
          />
        </section>
      )}
    </div>
  )
}
