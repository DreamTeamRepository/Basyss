import { queryOptions } from "@tanstack/react-query"

import {
  RegistrationsService,
  type TeamDelegatePublic,
  TeamsService,
} from "@/client"

/** La clave de todo lo de equipos de una organización, para invalidar. */
export const teamsKey = (slug: string) => ["organization", slug, "teams"]

export const teamsQueryOptions = (slug: string) =>
  queryOptions({
    queryKey: [...teamsKey(slug), "list"],
    queryFn: async () =>
      (await TeamsService.readTeams({ path: { org_slug: slug } })).data,
  })

/** Los equipos que delega el usuario actual. */
export const myTeamsQueryOptions = (slug: string) =>
  queryOptions({
    queryKey: [...teamsKey(slug), "mine"],
    queryFn: async () =>
      (
        await TeamsService.readTeams({
          path: { org_slug: slug },
          query: { mine: true },
        })
      ).data,
  })

/** Las inscripciones de un torneo. Cuelgan de los equipos: cambiar un equipo las invalida. */
export const registrationsKey = (slug: string, tournamentId: string) => [
  ...teamsKey(slug),
  "registrations",
  tournamentId,
]

export const registrationsQueryOptions = (slug: string, tournamentId: string) =>
  queryOptions({
    queryKey: registrationsKey(slug, tournamentId),
    queryFn: async () =>
      (
        await RegistrationsService.readRegistrations({
          path: { org_slug: slug, tournament_id: tournamentId },
        })
      ).data,
  })

/** Cómo se nombra a un delegado: su nombre o, si no lo cargó, su email. */
export const delegateName = (delegate: TeamDelegatePublic) =>
  delegate.full_name || delegate.email
