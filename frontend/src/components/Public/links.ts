/** El link público de un jugador, en un solo lugar: su perfil de carrera por el link
 * propio (E13.2) si lo tiene; si no (un menor, o todavía sin partidos que cuenten), su
 * página en el torneo. */
export const publicPlayerLink = (
  orgSlug: string,
  tournamentId: string,
  personId: string,
  link?: string | null,
) =>
  link
    ? ({ to: "/j/$link", params: { link } } as const)
    : ({
        to: "/$orgSlug/torneos/$tournamentId/jugadores/$personId",
        params: { orgSlug, tournamentId, personId },
      } as const)
