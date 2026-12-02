import { queryOptions } from "@tanstack/react-query"

import { type RosterRole, RosterService } from "@/client"
import { isNotFound } from "@/hooks/useOrganizations"
import { teamsKey } from "../Teams/queries"

/**
 * La clave de los planteles de una organización. Cuelga de la de los equipos: dar de
 * baja una inscripción (que invalida los equipos) también invalida su plantel.
 */
export const rostersKey = (slug: string) => [...teamsKey(slug), "rosters"]

export const rosterQueryOptions = (
  slug: string,
  tournamentId: string,
  registrationId: string,
  includeInactive: boolean,
) =>
  queryOptions({
    queryKey: [...rostersKey(slug), registrationId, { includeInactive }],
    queryFn: async () =>
      (
        await RosterService.readRoster({
          path: {
            org_slug: slug,
            tournament_id: tournamentId,
            registration_id: registrationId,
          },
          query: { include_inactive: includeInactive },
        })
      ).data,
    retry: (failureCount, error) => !isNotFound(error) && failureCount < 3,
  })

/** Los planteles de un equipo: uno por torneo en el que está inscripto. */
export const teamRostersQueryOptions = (slug: string, teamId: string) =>
  queryOptions({
    queryKey: [...rostersKey(slug), "team", teamId],
    queryFn: async () =>
      (
        await RosterService.readTeamRosters({
          path: { org_slug: slug, team_id: teamId },
        })
      ).data,
  })

export const playersLabel = (count: number) =>
  count === 1 ? "1 jugador" : `${count} jugadores`

/** Dónde está un plantel: la organización, el torneo y la inscripción. */
export interface RosterRef {
  orgSlug: string
  tournamentId: string
  registrationId: string
}

export const rosterPath = (ref: RosterRef) => ({
  org_slug: ref.orgSlug,
  tournament_id: ref.tournamentId,
  registration_id: ref.registrationId,
})

export const JERSEY_ERROR = "La camiseta va del 0 al 99"

/** La camiseta escrita en un campo: vacía es ninguna. */
export const parseJersey = (value: string): number | null | undefined => {
  const trimmed = value.trim()
  if (!trimmed) return null
  if (!/^\d{1,2}$/.test(trimmed)) return undefined
  return Number(trimmed)
}

/** Las personas de la organización que se pueden sumar al plantel con ese rol. */
export const candidatesQueryOptions = (
  ref: RosterRef,
  role: RosterRole,
  q: string,
) =>
  queryOptions({
    queryKey: [
      ...rostersKey(ref.orgSlug),
      ref.registrationId,
      "candidates",
      { role, q },
    ],
    queryFn: async () =>
      (
        await RosterService.readRosterCandidates({
          path: rosterPath(ref),
          query: { role, q: q || null },
        })
      ).data,
  })

/** El cuerpo técnico: DT y asistentes. */
export type StaffRole = Exclude<RosterRole, "player">

export const isStaff = (role: RosterRole): role is StaffRole =>
  role !== "player"

export const STAFF_ROLE_LABEL: Record<StaffRole, string> = {
  head_coach: "DT",
  assistant_coach: "Asistente",
}

/** Asistentes activos que admite el plantel (FIBA anota uno en la planilla). */
export const MAX_ASSISTANT_COACHES = 2
