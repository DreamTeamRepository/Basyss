import { queryOptions } from "@tanstack/react-query"

import { FixturesService, StagesService } from "@/client"
import { tournamentKey } from "@/components/Tournaments/queries"

/** Las fases del torneo, con sus cuadros y cupos. Cuelgan del torneo. */
export const stagesKey = (slug: string, tournamentId: string) => [
  ...tournamentKey(slug, tournamentId),
  "stages",
]

export const stagesQueryOptions = (slug: string, tournamentId: string) =>
  queryOptions({
    queryKey: stagesKey(slug, tournamentId),
    queryFn: async () =>
      (
        await StagesService.readStages({
          path: { org_slug: slug, tournament_id: tournamentId },
        })
      ).data,
  })

/** Lo generado de un cuadro. Cuelga de las fases: cambiar el formato lo invalida. */
export const fixtureKey = (
  slug: string,
  tournamentId: string,
  groupId: string,
) => [...stagesKey(slug, tournamentId), "fixture", groupId]

export const fixtureQueryOptions = (
  slug: string,
  tournamentId: string,
  groupId: string,
) =>
  queryOptions({
    queryKey: fixtureKey(slug, tournamentId, groupId),
    queryFn: async () =>
      (
        await FixturesService.readFixture({
          path: {
            org_slug: slug,
            tournament_id: tournamentId,
            group_id: groupId,
          },
        })
      ).data,
  })
