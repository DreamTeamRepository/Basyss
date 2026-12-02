import { useQuery, useSuspenseQuery } from "@tanstack/react-query"
import { createFileRoute, useNavigate } from "@tanstack/react-router"
import { useEffect, useMemo, useState } from "react"

import type { PersonRole } from "@/client"
import { DataTable } from "@/components/Common/DataTable"
import SearchInput from "@/components/Common/SearchInput"
import AddPerson from "@/components/People/AddPerson"
import { getPeopleColumns } from "@/components/People/columns"
import { PendingRows, PeopleForbidden } from "@/components/People/PageStates"
import { peopleQueryOptions } from "@/components/People/queries"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import useAuth from "@/hooks/useAuth"
import useDebouncedValue from "@/hooks/useDebouncedValue"
import { organizationQueryOptions } from "@/hooks/useOrganizations"
import {
  canManagePeople,
  canReadPeople,
  isPersonRole,
  PERSON_ROLE_PLURALS,
  PERSON_ROLES,
} from "@/lib/people"

type PeopleSearch = { role?: PersonRole; q?: string }

const ALL = "all"

export const Route = createFileRoute("/_layout/$orgSlug/admin/personas/")({
  component: People,
  validateSearch: (search: Record<string, unknown>): PeopleSearch => ({
    role: isPersonRole(search.role) ? search.role : undefined,
    q: typeof search.q === "string" && search.q ? search.q : undefined,
  }),
  head: () => ({
    meta: [
      {
        title: "Personas · Basyss",
      },
    ],
  }),
})

function People() {
  const { orgSlug } = Route.useParams()
  const { role, q } = Route.useSearch()
  const navigate = useNavigate({ from: Route.fullPath })
  const { user } = useAuth()
  // El layout de la organización ya la cargó.
  const { data: organization } = useSuspenseQuery(
    organizationQueryOptions(orgSlug),
  )

  // La búsqueda va a la dirección cuando deja de escribir.
  const [search, setSearch] = useState(q ?? "")
  const debouncedSearch = useDebouncedValue(search.trim())
  useEffect(() => {
    if ((q ?? "") === debouncedSearch) return
    navigate({
      search: (prev) => ({ ...prev, q: debouncedSearch || undefined }),
      replace: true,
    })
  }, [debouncedSearch, q, navigate])

  if (!canReadPeople(organization.roles, user)) {
    // Sin el usuario todavía no se sabe si es administrador de la plataforma.
    if (!user) return <PendingRows />
    return <PeopleForbidden orgSlug={orgSlug} />
  }

  const canManage = canManagePeople(organization.roles, user)
  const currentRole = role ?? ALL

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Personas</h1>
          <p className="text-muted-foreground">
            Jugadores, entrenadores, delegados y árbitros de {organization.name}
          </p>
        </div>
        {canManage && <AddPerson orgSlug={orgSlug} />}
      </div>

      <Tabs
        value={currentRole}
        onValueChange={(value) =>
          navigate({
            search: (prev) => ({
              ...prev,
              role: isPersonRole(value) ? value : undefined,
            }),
          })
        }
        className="gap-4"
      >
        <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
          <div className="max-w-full overflow-x-auto">
            <TabsList aria-label="Filtrar por rol">
              <TabsTrigger value={ALL}>Todos</TabsTrigger>
              {PERSON_ROLES.map((personRole) => (
                <TabsTrigger key={personRole} value={personRole}>
                  {PERSON_ROLE_PLURALS[personRole]}
                </TabsTrigger>
              ))}
            </TabsList>
          </div>
          <SearchInput
            label="Buscar por nombre, apellido o documento"
            placeholder={
              canManage ? "Nombre, apellido o documento" : "Nombre o apellido"
            }
            value={search}
            onChange={setSearch}
          />
        </div>
        <TabsContent value={currentRole}>
          <PeopleTable
            orgSlug={orgSlug}
            role={role}
            q={q}
            // El documento solo lo ven quienes gestionan.
            showDocument={canManage}
          />
        </TabsContent>
      </Tabs>
    </div>
  )
}

function PeopleTable({
  orgSlug,
  role,
  q,
  showDocument,
}: {
  orgSlug: string
  role?: PersonRole
  q?: string
  showDocument: boolean
}) {
  const { data, isPending, isPlaceholderData } = useQuery(
    peopleQueryOptions(orgSlug, { role, q }),
  )
  const columns = useMemo(
    () => getPeopleColumns(orgSlug, showDocument),
    [orgSlug, showDocument],
  )

  if (isPending) return <PendingRows />

  const people = data?.data ?? []
  const missingConsent = people.filter((person) => person.needs_consent).length
  return (
    <div
      className="flex flex-col gap-2"
      aria-busy={isPlaceholderData || undefined}
    >
      <p className="text-sm text-muted-foreground" aria-live="polite">
        {people.length === 1 ? "1 persona" : `${people.length} personas`}
        {missingConsent > 0 &&
          ` · ${missingConsent} ${missingConsent === 1 ? "menor" : "menores"} sin consentimiento`}
      </p>
      <DataTable columns={columns} data={people} />
    </div>
  )
}
