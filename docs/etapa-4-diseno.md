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
