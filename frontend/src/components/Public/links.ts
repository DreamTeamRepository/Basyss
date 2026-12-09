/** El link público de un jugador, en un solo lugar.
 *
 * TODO(E13.2): cuando exista el link propio (`/j/<nombre-apellido>`), el jugador
 * enlaza a su perfil de carrera; por ahora, a su página en el torneo. */
export const publicPlayerLink = (
  orgSlug: string,
  tournamentId: string,
  personId: string,
) =>
  ({
    to: "/$orgSlug/torneos/$tournamentId/jugadores/$personId",
    params: { orgSlug, tournamentId, personId },
  }) as const
