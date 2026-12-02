# Etapa 6 · Contrato de diseño

Acuerdo de nombres para las tareas de la etapa 6 (#58). Complementa `docs/etapa-4-diseno.md` y el ADR 0002.

## Alineación (E6.1)

- Dominio puro `app/domain/lineup.py`: hasta `lineup_max_players` del reglamento, sin repetir jugador ni camiseta,
  exactamente 5 titulares, a lo sumo un capitán; `is_active_on` para el plantel vigente el día del partido.
- Tablas `game_lineup` (partido + inscripción + entrenador, una por equipo) y `game_lineup_player` (entrada del
  plantel, camiseta, titular, capitán). Migración `b07b18dcb658`.
- `services/lineups.py`: el equipo tiene que jugar el partido (con equipos ya definidos, E4.5); los jugadores, del
  plantel de esa inscripción vigentes el día del partido (día programado en la hora de Argentina; sin día, hoy); la
  camiseta, la mandada o la del plantel; el entrenador, una persona con rol entrenador. Guardar reemplaza todo.
- Permisos: administrador, planillero del partido y delegados del equipo; un partido cerrado, solo el administrador.
- API: `GET .../games/{game_id}/lineups` (los dos equipos y `max_players`) y
  `PUT .../games/{game_id}/lineups/{registration_id}`.
- Sin pantalla todavía: llega con la planilla (E6.2).
