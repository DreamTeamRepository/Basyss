# Etapa 4 · Contrato de diseño

Acuerdo de nombres y relaciones para que las tareas de la etapa 4 (#41) encajen. Complementa los ADR 0002 y 0008, el
contrato de la etapa 3 (`docs/etapa-3-diseno.md`) y `GLOSSARY.md`. Si una tarea necesita apartarse, lo dice en su PR y
actualiza este archivo.

## Integración

- Las tareas que hacen los agentes salen de `integracion` y van por PR a `integracion` (ADR 0011). El resto, como en la
  etapa 3.
- La migración de cada tarea sale de la cabeza de la rama de integración; si dos chocan, se re-encadena al integrar.

## Estados del partido (E4.1)

- Dominio puro `app/domain/game_status.py`: `GameStatus` (`scheduled` · `live` · `final` · `closed`, el mismo enum
  que usa el modelo `Game`), `Actor` (`admin` · `scorekeeper` · `other`), `TRANSITIONS`, `check_transition` (409 si el
  paso no existe, 403 si no le toca a quien lo pide), `allowed_targets` e `is_correction`.

  | De → a | Quién |
  | --- | --- |
  | programado → en juego | planillero del partido, administrador |
  | en juego → finalizado | planillero del partido, administrador |
  | programado → finalizado | administrador (resultado que llega después, W.O.) |
  | finalizado → cerrado | administrador |
  | cerrado → finalizado (reabrir) | administrador, queda como corrección |

  Nada vuelve a programado: un partido en juego o finalizado ya puede tener resultado.
- "Planillero del partido": usuario con membresía `scorekeeper` asignado a ese partido (`scorekeeper_user_id`). El
  administrador es el de la organización o el de la plataforma.
- `GameCorrection` (tabla `game_correction`): `game_id`, `user_id` (null si se borró el usuario), `field`, `before`,
  `after` (JSON) y `created_at`. Todo cambio a un partido **cerrado** deja una; nunca se edita ni se borra.
  `services/game_status.py`: `actor_for`, `change_status`, `record_correction` (sin commit, para usar dentro de la
  transacción del cambio: E4.2 la usa para el resultado) y `list_corrections`.
- API:
  - `POST .../tournaments/{id}/games/{game_id}/status` con `{"status": ...}` → `GamePublic`.
  - `GET .../tournaments/{id}/games/{game_id}/corrections` (administrador) → de la más nueva a la más vieja, con
    `user_name`.
- Un cuadro con partidos jugados (cualquier estado distinto de programado) no borra su fixture ni regenera su llave
  (409, `fixtures.ensure_no_played_games`). Todos contra todos ya no se regeneraba con partidos no programados.
- Sin pantalla propia: los botones de estado llegan con la carga del resultado (E4.2).

## Resultado (E4.2)

- Dominio puro `app/domain/results.py`: `Outcome` (`played` · `forfeit` · `default_loss`), `Side` (`home` · `away`),
  `build_result` y `classification_points`.
  - Jugado: sin empate. Parciales opcionales: uno por cuarto del reglamento y uno por suplementario; suman el
    resultado, y antes de cada suplementario el partido estaba empatado.
  - W.O. (FIBA art. 20): 20 a 0 para el rival, sin parciales; el ausente suma `points_forfeit`.
  - Derrota por default (art. 21): si el ganador iba arriba queda ese resultado; si no, 2 a 0. Suma `points_loss`.
- `Game` suma `home_score`, `away_score`, `periods` (JSON `[[local, visitante], ...]`), `outcome` y `loser_side` (solo
  W.O. y default). Los tantos y `loser_side` son del local y el visitante **tal como se muestran**: en una serie al
  mejor de N, el local de cada partido sale de `top_side_hosts` (E4.5 lo tiene que traducir al lado del cruce).
- `PUT .../games/{game_id}/result` (`services/results.py`): el planillero del partido en juego o finalizado; el
  administrador también en programado (pasa a finalizado) y en cerrado (corrección `field="result"` con el antes y el
  después). Finalizar un partido sin resultado: 409.
- Pantalla: `components/Games/GameResultDialog.tsx` (cómo terminó, tantos, parciales opcionales con suplementarios, y
  los botones de estado que le tocan a cada uno). En el fixture, cada partido muestra su resultado y estado
  (`GameResultText`) y el administrador tiene "Resultado"; un partido finalizado o cerrado ya no muestra "Programar".
  En "Tus partidos", el planillero tiene "Resultado" en sus partidos.

## Tabla de posiciones (E4.3)

- Dominio puro `app/domain/standings.py`: `compute_standings(slots, games, ruleset)` siempre desde cero, con
  `FinishedGame` (cupos + `Result`). Cuentan los partidos finalizados o cerrados con resultado; un partido en juego no.
  Puntos con `classification_points` (W.O.: `points_forfeit` al ausente). Orden provisorio: puntos y, empatados, el
  orden de los cupos (el Apéndice D llega en E4.4). `STANDINGS_VERSION` dice con qué cálculo salió cada fila.
- `StandingRow` (tabla `standing_row`): una fila por cupo con posición, PJ, PG, PP, TF, TC y puntos. Se reescribe
  entera en la misma transacción que cada resultado o cambio de estado (`services/standings.refresh_group`, sin commit).
- Reconstruir: `POST .../groups/{id}/standings/rebuild` (administrador) o `uv run python -m app.rebuild_standings` para
  todos los cuadros. El test `test_rebuilding_gives_the_same_table` juega una temporada al azar (con W.O., defaults,
  cierres y correcciones) y compara la guardada con la calculada después de cada cambio.
- `GET .../groups/{id}/standings` (cualquier miembro): filas con `label`, `team` y `diff`. 409 en un cuadro de
  eliminación. Pantalla: `components/Standings/StandingsTable.tsx`, arriba de las fechas en el fixture de un cuadro todos
  contra todos.

## Desempate del Apéndice D (E4.4)

- En `app/domain/standings.py`, entre equipos con los mismos puntos y en este orden (FIBA D.1.2): puntos entre los
  empatados, diferencia entre ellos, tantos a favor entre ellos, diferencia general y tantos a favor generales. Cada vez
  que un criterio ubica a alguien, los que siguen empatados empiezan de nuevo desde el primero, solo entre ellos
  (D.1.3). Si nada los separa, FIBA sortea: acá quedan en el orden de los cupos con el criterio `draw` (lo decide la
  organización).
- Cada fila guarda su `criterion` (`Criterion`: `points`, `head_to_head_points`, `head_to_head_diff`,
  `head_to_head_points_for`, `diff`, `points_for`, `draw`); la API suma `criterion_name` para mostrar. Migración
  `6e49cef91629` (las filas viejas quedan en `points` hasta reconstruirlas). `STANDINGS_VERSION` pasa a 2.
- Pantalla: la columna "Desempate" de la tabla muestra el criterio de las posiciones empatadas en puntos.

## Avance automático (E4.5)

- Todo se calcula **al leer** (ADR 0002), no se guarda:
  - `services/stages.load_format` resuelve los cupos "posición N del cuadro X" cuando el cuadro de origen (todos
    contra todos) tiene todos sus partidos finalizados o cerrados, con su tabla guardada (`TournamentFormat.resolved`,
    `registration_of`). La etiqueta y el equipo del cupo pasan a ser los del equipo, también en el Formato.
  - `knockout_fixture._advance` completa la llave: un cruce se define cuando un lado llega a `best_of // 2 + 1`
    victorias; su ganador y su perdedor pasan a los cruces que los esperan (final y tercer puesto). Con reacomodo mejor
    contra peor, los cruces de una ronda intermedia se arman con `reseed_next_round` cuando se definió toda la ronda
    anterior (contando los que pasaron directo).
- `MatchupSidePublic.registration_id`: el equipo del lado cuando ya se sabe.
- Un partido sin sus dos equipos no se pone en juego ni recibe resultado (409, `schedule.ensure_teams_known`).
- Los cuadros de eliminación no alimentan posiciones de otros cuadros (no hace falta para la Liga Empresarial).
- Si se reabre o corrige un partido del cuadro de origen, los cupos vuelven a "posición N" hasta que termine de nuevo;
  si los partidos de la fase siguiente ya se jugaron, quedan con sus resultados. **A revisar** si conviene bloquear eso.

## Semilla de desarrollo (E4.7)

- `backend/app/seed_liga.py` (`FASTAPI_ENV=development uv run python -m app.seed_liga`): borra la organización
  `liga-empresarial` (primero sus torneos, por los planteles) y la recrea por la API como administrador de la plataforma.
  Sede SSD, los 7 equipos, reglamento con cuartos de 8 y 15 por alineación, 10 jugadores inventados por equipo
  (documentos fijos desde 90.000.000, así se vuelven a vincular), fase regular programada los sábados desde el 7/3/2026
  y jugada con márgenes al azar donde el mejor puesto real gana siempre, y la fase final armada sin jugar.
- Sin `FASTAPI_ENV=development` sale con error: nunca corre en producción.

## Aceptación (E4.8)

- `backend/tests/api/routes/test_acceptance_resultados.py`: el Apertura entero cargando solo resultados (con un W.O. y
  un empate triple circular que se decide por la diferencia entre sí), Copa de Oro con semis, final y tercer puesto, y
  Copa de Plata triangular. La tabla y las llaves coinciden con el caso resuelto a mano del docstring, y reconstruir las
  tablas da lo mismo.
