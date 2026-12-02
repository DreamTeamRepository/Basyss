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

## Planilla posterior (E6.2)

- Dominio puro `app/domain/box_score.py`: `StatLine` (dobles, triples y libres convertidos e intentados, rebotes
  ofensivos y defensivos, asistencias, robos, pérdidas, tapas, faltas cometidas y recibidas, minutos opcionales),
  `check_line` (nada negativo, convertidos ≤ intentados, faltas ≤ `personal_foul_limit`, minutos ≤ 70) y
  `points_warning`. Los puntos salen de los tiros.
- `Game.detail_level` (`DetailLevel`: `result_only` · `box_score` · `play_by_play`, ADR 0002) y tabla
  `box_score_line` (partido, inscripción, entrada del plantel y los totales). Migración `b4ac5a273c10`.
- `services/box_scores.py`: solo jugadores de la alineación (sin alineación, 409); administrador y planillero del
  partido, en juego o finalizado (cerrado, solo administrador); un W.O. no lleva planilla. Guardar reemplaza la planilla
  del equipo y sube el partido a `box_score` sin tocar el resultado. Si la suma no da el resultado, `warning`.
- API: `GET .../games/{id}/box-score` y `PUT .../games/{id}/box-score/{registration_id}`.
- Pantalla: pendiente (diálogo de alineación + planilla para el planillero).

## Estadísticas acumuladas (E6.3)

- `app/domain/box_score.aggregate` suma las líneas por clave en `Totals`, siempre desde cero.
- Tabla `player_tournament_stats` (torneo, inscripción, persona en la organización, partidos y totales), migración
  `27ead1fcfe67`. Cuentan las planillas de partidos finalizados o cerrados. `services/player_stats.refresh_tournament`
  la reescribe en la misma transacción que cada planilla o cambio de estado; `rebuild_all` (y
  `uv run python -m app.rebuild_standings`) la reconstruye.
- Por partido, la planilla misma; por equipo, se suma al leer (`GET .../tournaments/{id}/stats` devuelve jugadores y
  equipos). **Por organización todavía no hay endpoint**: se suma de las filas del jugador en todos sus torneos.

## Valoración y MVP (E6.4)

- Dominio puro `app/domain/efficiency.py`: valoración FIBA (puntos + rebotes + asistencias + robos + tapas + faltas
  recibidas − tiros de campo errados − libres errados − pérdidas − faltas cometidas), `game_mvp` y `tournament_mvp`.
- Desempates: partido y fecha, mayor valoración → equipo ganador → más puntos → orden alfabético. Torneo, mayor
  valoración promedio entre los que jugaron al menos `leaders_min_games_percent` de los partidos de su equipo →
  valoración total → puntos → orden alfabético.
- API: `efficiency` en cada línea de la planilla y `mvp` del partido (`GET .../box-score`); en `GET .../stats`,
  `efficiency` y `efficiency_average` por jugador, `mvp` del torneo y `round_mvps` (uno por fecha o ronda con
  planillas; "ganador" para el desempate = el equipo con más puntos en la planilla de ese partido).

## Líderes (E6.5)

- `app/domain/efficiency.leaders`: por promedio por partido en puntos, rebotes, asistencias, robos, tapas y
  valoración (`LEADER_STATS`), entre los que jugaron al menos `leaders_min_games_percent` de los partidos de su equipo
  (redondeando para arriba). Empatados: más total y después orden alfabético. Los 5 primeros.
- `GET .../tournaments/{id}/leaders`, desde la proyección de E6.3.
