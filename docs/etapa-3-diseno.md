# Etapa 3 · Contrato de diseño

Acuerdo de nombres y relaciones para que las tareas de la etapa 3 (#30), hechas en paralelo, encajen. Complementa el
ADR 0008 y `GLOSSARY.md`. Si una tarea necesita apartarse, lo dice en su PR y actualiza este archivo.

## Integración

- Rama de integración `etapa-3`. Cada tarea: rama `eN.M-nombre` desde `etapa-3` y PR **a `etapa-3`** (no a main).
- La migración de cada tarea sale de la cabeza de `etapa-3` al momento de empezar. Si dos ramas paralelas chocan, se
  re-encadena al integrar (una sola cabeza).
- El cliente del frontend y `routeTree.gen.ts` se regeneran, nunca se resuelven a mano.

## Modelos (código en inglés, ver la tabla de `AGENTS.md`)

Todo cuelga de una organización y se busca siempre dentro de la del contexto (ADR 0003).

| Modelo | Qué es | Campos clave |
| --- | --- | --- |
| `Tournament` | Torneo | `organization_id`, `season_id`, `category_id`, `name`; único por (organización, temporada, categoría, nombre). `ruleset`: JSON con **solo** lo que difiere de FIBA |
| `Ruleset` | Reglamento efectivo (no es tabla) | Pydantic con los valores FIBA por defecto; `effective_ruleset(overrides)` en un módulo de dominio puro |
| `Team` | Equipo de la organización | `name` (único por organización), `short_name` (sigla, hasta 6) |
| `TeamDelegate` | Usuario delegado de un equipo | `team_id`, `user_id` (usuario con membresía `delegate` en la organización) |
| `Invitation.team_id` | Invitación a ser delegado de un equipo (E3.13) | nullable, solo con el rol `delegate`; `ondelete="CASCADE"` (borrar el equipo borra sus invitaciones) |
| `Registration` | Inscripción de un equipo en un torneo | `tournament_id`, `team_id`; único por (torneo, equipo) |
| `RosterEntry` | Persona en el plantel de una inscripción | `registration_id`, `org_person_id`, `role` (`player` · `head_coach` · `assistant_coach`, E3.16), `joined_on`, `left_on` (nullable), `jersey_number` (opcional, solo jugadores) |
| `Stage` | Fase de un torneo | `tournament_id`, `name`, `order` |
| `Group` | Cuadro de una fase | `stage_id`, `name`, `order` (1..n dentro de la fase), `format` (`round_robin` · `knockout`), `legs` (1 o 2, todos contra todos), `best_of` (1, 3, 5 o 7, eliminación), `reseeding` (`fixed` · `best_vs_worst`), `third_place` (bool) |
| `GroupSlot` | Cupo de un cuadro | `group_id`, `seed` (1..n), y **o bien** `registration_id` (equipo conocido) **o bien** `source_group_id` + `source_position` ("posición N del cuadro X", se resuelve en la etapa 4) |
| `Round` | Fecha (todos contra todos) o ronda (eliminación) | `group_id`, `number`, `name` ("Fecha 3", "Semifinal", "Final", "Tercer puesto") |
| `Matchup` | Cruce de eliminación | `group_id`, `round_id`, `number` (el de `MatchupSpec`), `best_of`, lados `home`/`away`: cada uno es un cupo (`*_slot_id`), el ganador/perdedor de otro cruce (`*_from_matchup_id` + `*_from_result`: `winner` · `loser`) o **ninguno** (rondas intermedias con reacomodo `best_vs_worst`: se completan al avanzar, en la etapa 4) |
| `Game` | Partido | `organization_id`, `group_id`, `round_id`, `matchup_id` (nullable; en eliminación), `home_slot_id`/`away_slot_id` (todos contra todos; en eliminación salen del cruce), `game_number` (dentro de la serie), `status` (`scheduled` por ahora), `scheduled_at` (nullable), `venue_id` (nullable), `scorekeeper_user_id` (nullable) |
| `GameReferee` | Árbitro de un partido | `game_id`, `org_person_id` (persona con rol árbitro) |

- La **fecha libre** no es un partido: es el cupo que no juega en una fecha (se calcula y se muestra).
- Los nombres que se muestran de un cupo sin equipo: "1° de Fase regular" (posición + nombre del cuadro de origen).
- El **planillero** es un usuario con membresía `scorekeeper`; los **árbitros** son personas con rol árbitro.

## Dominio puro (sin base ni HTTP)

Paquete `app/domain/` con funciones puras y tests unitarios propios:

- `ruleset.py`: valores FIBA y `effective_ruleset`. Reglas (nombre en el código, FIBA, rango): `period_count` 4 (1–8),
  `period_minutes` 10 (1–20), `overtime_minutes` 5 (1–10), `personal_foul_limit` 5 (1–10), `team_foul_limit` 4 (1–10,
  faltas de equipo por cuarto antes del bonus), `timeouts_first_half` 2, `timeouts_second_half` 3 (0–10),
  `timeouts_per_overtime` 1 (0–5), `points_win` 2, `points_loss` 1, `points_forfeit` 0 (0–10; ganado > perdido ≥ W.O.),
  `lineup_max_players` 12 (1–30; el tope del plantel se valida en la etapa 6) y `leaders_min_games_percent` 50 (0–100).
  El mínimo para los líderes es un **porcentaje de los partidos de su equipo** y no una cantidad fija, para que sirva
  igual en un torneo de 6 fechas que en uno de 20; FIBA no lo fija, el 50 % es el valor de BasquetApp.
  `apply_overrides(actuales, cambios)` edita: una regla en null o con el valor FIBA deja de ser un cambio.
- `round_robin.py` (hecho, #97): `round_robin(n, legs=1) -> list[RoundSpec]` con `number`, `leg`, `name` ("Fecha N"),
  `games` (`Pairing(home, away)`, índices 0..n-1 = `seed - 1`) y `bye`. La segunda rueda invierte la localía.
- `knockout.py` (hecho, #97): `build_knockout(n, reseeding, third_place, best_of) -> KnockoutBracket` con `rounds`
  (`number`, `name`, `matchups`), `bye_seeds`; cada `MatchupSpec` tiene `number`, `home`/`away` (`SeedSide(seed)`,
  `FromMatchup(matchup, WINNER|LOSER)` o `None`), `best_of`, `max_games`, `wins_needed`. `reseed_next_round` para la
  etapa 4. `Reseeding` y `MatchupResult` son `StrEnum` reutilizables por los modelos. Parámetros inválidos: `DomainError`.
  `best_of` es uno de `BEST_OF_OPTIONS` (1, 3, 5, 7) y `top_side_hosts(game_number, best_of)` da la localía (E3.12).
- `draw.py` (E3.12): `draw_order(items, rng=None)`, un orden sorteado con `random.SystemRandom` (los tests pasan un
  `random.Random` con semilla).

## Permisos

- Leer: cualquier miembro de la organización.
- Escribir: el administrador de la organización (y el de la plataforma). Excepción: el delegado de un equipo gestiona el
  plantel de las inscripciones de **sus** equipos.

## Servicios para reutilizar (E3.4)

- `app/services/teams.py`: `get_team(session, organization, team_id)` (404 si no es de la organización),
  `is_team_delegate(session, team, user)` y `delegated_team_ids(session, organization, user)`. Al quitarle a un usuario la
  membresía de delegado, deja de ser delegado de sus equipos. `GET /orgs/{org_slug}/teams?mine=true` lista los equipos
  que delega el usuario actual.
- `app/services/registrations.py`: `get_registration(session, organization, registration_id, tournament_id=None)` (404
  si no es de un torneo de la organización o, con `tournament_id`, de ese torneo) y `list_registrations`. La baja de una
  inscripción tiene un `TODO(E3.5/E3.6)` para cuando tenga plantel o cupos. Borrar un torneo borra sus inscripciones
  (`ondelete="CASCADE"`); un equipo inscripto no se borra (409).
- `app/errors.py` suma `UnprocessableError` (422) para un dato válido que no se puede usar.

## Delegado desde el equipo (E3.13)

- El atajo para no pasar por Miembros: `POST /orgs/{org_slug}/teams/{team_id}/delegate-invitations` (administrador)
  con `{email}` devuelve `TeamDelegateInvited` (`team` y `invitation`, que es `InvitationCreated` o `null`).
  - Si el email ya es de un **delegado de la organización**, queda asignado al equipo en el acto (`invitation: null`,
    sin email): ya aceptó ser delegado.
  - Si no (sin cuenta, de otra organización o **miembro con otro rol**), se crea una invitación con el rol `delegate` y
    `team_id`. Como cualquier invitación a quien ya tiene cuenta, el rol nuevo no se suma sin que la persona lo acepte
    con esa cuenta. Al aceptarla, la membresía de delegado y la asignación al equipo se guardan en la misma
    transacción (`accept_invitation` → `teams.assign_delegate`, sin commit propio).
  - Sin email configurado, `invitation.link` trae el link para copiarlo, como "Invitar miembro".
- Reutiliza `organizations.invite(..., team=...)`: reenviar reemplaza la invitación pendiente del mismo email, rol **y
  equipo** (la misma persona puede tener invitaciones pendientes para dos equipos y una común de delegado). El email
  dice "delegado del equipo X" y `InvitationPreview.team_name` lo muestra en la pantalla para aceptar.
- `InvitationPublic` suma `team_id` y `team_name`: en Miembros, la invitación dice de qué equipo; en Equipos, el
  diálogo de delegados lista las pendientes de ese equipo ("Invitación pendiente", con Anular, que es
  `DELETE /orgs/{org_slug}/invitations/{id}`, y Reenviar, ver E3.15). Invitar de nuevo al mismo email sigue
  reemplazando la anterior.

## Reenviar invitaciones (E3.15)

- `POST /orgs/{org_slug}/invitations/{invitation_id}/resend` (administrador) devuelve `InvitationCreated`. Vale para
  toda invitación, porque comparten el modelo `Invitation`: de miembro, de delegado de un equipo (`team_id`) y de
  reclamo de una persona (`person_id`). 404 si es de otra organización; 409 si ya se aceptó o se anuló, si la persona
  ya fue reclamada o si el email ya tiene ese rol (como al invitar).
- **Renueva el vencimiento y cambia el token**: el link anterior deja de servir (lo más seguro: un link viejo que
  quedó en un chat no se puede usar). Es la misma invitación (mismo id y fecha de envío original), no una nueva, así
  la lista no suma una "Anulada" que nadie anuló. Sin migración.
- También se reenvía una **vencida**: vuelve a quedar pendiente. Anular sigue siendo solo para las pendientes.
- Manda el mismo email que al invitar (`organizations._send_invitation_email`, compartido con `invite`). Sin email
  configurado, `link` trae el link nuevo para copiarlo, como "Invitar miembro".
- Pantalla: "Reenviar" junto a "Anular" en las invitaciones de Miembros (pendientes y vencidas) y en las pendientes del
  diálogo de delegados del equipo (`components/Organization/ResendInvitation.tsx`). Toast "Reenviamos la invitación a
  x@y.com" o, sin email, el diálogo "Link nuevo" con el link para copiar. Las de reclamo se reenvían desde Miembros
  (la ficha de la persona no lista sus invitaciones).

## Servicios para reutilizar (E3.5)

- `app/services/rosters.py`: `list_roster(session, registration, include_inactive=False)`, `can_manage_roster`
  (administrador, o delegado del equipo de la inscripción), `team_rosters` (los planteles de un equipo, uno por torneo).
  Un jugador está activo mientras no tiene `left_on`; cada paso por un plantel va de `joined_on` a `left_on` (sin
  incluir), y `app/domain/roster.py` valida que no se pisen los pasos por el mismo plantel. La alineación (etapa 6) toma
  los activos.
- API: `/orgs/{org_slug}/tournaments/{tournament_id}/registrations/{registration_id}/roster` (`include_inactive`,
  `POST` uno o varios, `POST /new-player`, `PATCH /{entry_id}`, `POST /{entry_id}/leave`, `DELETE /{entry_id}` solo
  administrador) y `/orgs/{org_slug}/teams/{team_id}/rosters`.
- La baja de una inscripción borra su plantel (`ondelete="CASCADE"`). No se quita de la organización a una persona que
  está en algún plantel (409), y la fusión de personas mueve sus planteles.

## Planteles: sin pases y altas hasta los playoffs (E3.11)

Lo decidió la liga al cerrar la etapa: "el pase de jugador a mitad de torneo no se permite; se permite sumar jugadores
hasta la fase de playoffs".

- **Sin pases.** Quien estuvo en el plantel de un equipo de un torneo, activo o dado de baja, no entra en el de otro
  equipo del mismo torneo: 409 "X ya está (o ya estuvo) en el plantel de <equipo> en este torneo: no se permiten pases
  a mitad de torneo". Vale para el alta de una persona de la organización y para "Persona nueva" cuando el documento es
  de alguien que ya está en otro equipo. Al mismo equipo puede volver después de una baja (otra entrada, en fechas que
  no se pisen con la anterior). En otro torneo puede jugar en cualquier equipo.
- **Altas hasta los playoffs.** La fase de playoffs es la primera, por orden, con al menos un cuadro de eliminación.
  Las altas de cualquier equipo (administrador o delegado) cierran el día de Argentina de su primer partido programado:
  desde ese día, 409 "Las altas cerraron: la fase de playoffs empezó el dd/mm". Con las altas abiertas, la fecha de
  alta (al dar de alta o al corregirla) tiene que ser anterior a ese día. Sin esa fase, o sin partidos con día, las
  altas siguen abiertas. Las bajas y los cambios de camiseta siguen siempre.
- Dominio: `roster_closed(today, closes_on)`, `check_roster_open` y `check_joined_before` en `app/domain/roster.py`.
  Servicio: `roster_closes_on(session, tournament_id)` y `roster_closing` en `app/services/rosters.py`.
- API: `GET .../roster` suma `roster_closes_on` (fecha o null) y `roster_closed`. La pantalla del plantel lo avisa ("Las
  altas cierran el dd/mm, cuando empiezan los playoffs" o "Las altas cerraron el dd/mm…") y, cerradas, deshabilita
  "Dar de alta jugadores".
- La fusión de personas (administrador de la plataforma) no frena por pases: corrige una carga duplicada.

## Alta pensada para el delegado y cuerpo técnico (E3.16)

Lo pidió la liga en el testing de la etapa: el delegado recibe la invitación al cargar el equipo y arma su plantel a
medida que lo arma, con jugadores y DT. Las personas son de toda la plataforma y quedan en la organización de un
torneo al otro.

- **Alta de jugadores**: en el diálogo, "Persona nueva" es la primera pestaña y la que se abre. La otra es "Ya jugó en
  la liga" ("Jugadores de torneos anteriores o cargados por la organización"); con nadie para elegir (la primera
  temporada), un estado vacío lleva a "Persona nueva".
- **Lista para elegir**: `GET .../roster/candidates?role=&q=` (`RosterCandidatesPublic`, quien gestiona el plantel:
  administrador o delegado del equipo; si no, 403). La arma el backend (`rosters.list_candidates`): como jugador, las
  personas con rol jugador; para el cuerpo técnico, cualquiera de la organización (primero las que ya son
  entrenadores, `is_coach`). Saca a quien está o estuvo en el plantel de **otro** equipo del torneo (sin pases, con
  cualquier rol) y a quien ya está activo en **este** como jugador (o, para el cuerpo técnico, en el cuerpo técnico).
  Quien se dio de baja de este plantel aparece: puede volver.
- **Cuerpo técnico**: `RosterEntry.role` (`RosterRole` en `app/domain/roster.py`): `player` (por defecto; la migración
  `ee80b3b53531` deja así a todos los que había), `head_coach` (DT) y `assistant_coach` (asistente). El alta es la de
  siempre con `role`: `POST .../roster` (`RosterEntriesCreate.role`) y `POST .../roster/new-player`
  (`RosterNewPlayer.role`). La persona suma el rol `coach` en la organización si no lo tenía (en "Persona nueva", entra
  con `coach` en vez de `player`). `PATCH`, la baja y el borrado son los mismos; el rol no se cambia (el asistente que
  pasa a DT se da de baja como asistente y de alta como DT, y queda en el historial).
- Reglas (dominio puro `check_staff_room`, `check_jersey_allowed`, `closes_with_playoffs`; y en la base):
  - A lo sumo **un DT activo** (409 "El plantel ya tiene DT: dalo de baja antes de sumar otro";
    `uq_roster_entry_active_head_coach`) y **hasta dos asistentes** activos (409). FIBA anota un asistente en la
    planilla; el plantel admite dos para tener el reemplazo cargado.
  - **Sin camiseta**: 422 "El cuerpo técnico no lleva camiseta" (`ck_roster_entry_jersey_player`).
  - **Solo jugadores en los conteos**: `active_count` (del plantel y de `teams/{id}/rosters`) cuenta jugadores. La
    alineación (E6.1: `save_lineup` solo acepta entradas con `role = player`; el DT puede ser el entrenador del
    partido), y con ella la planilla, las estadísticas, los líderes y la valoración, toman solo jugadores (el consentimiento de menores
    también es solo para jugadores).
  - **Jugador y DT a la vez**: una persona puede estar activa como jugador y en el cuerpo técnico del mismo plantel (el
    jugador que dirige, común en las ligas de veteranos), pero no con dos roles del cuerpo técnico
    (`uq_roster_entry_active_player` y `uq_roster_entry_active_staff`, por grupo; las fechas no se pisan dentro de
    cada grupo).
  - **Sin pases** también para el cuerpo técnico: quien estuvo en otro equipo del torneo, con cualquier rol, no entra.
  - **Altas hasta los playoffs**: solo para jugadores. El cuerpo técnico se cambia siempre (un equipo puede cambiar de
    DT en los playoffs), y su fecha de alta puede ser de los playoffs.
- La fusión de personas deja una sola entrada activa por grupo (jugador o cuerpo técnico) en cada plantel.
- Pantalla: debajo de los jugadores, la sección "Cuerpo técnico" (`RosterView`, `DataTable` que se apila en el
  celular) con "Sumar al cuerpo técnico" (`AddStaff.tsx`: rol DT o Asistente, con el que no tiene lugar
  deshabilitado; "Persona nueva" o "Ya pasó por la liga", de a una persona), y Editar (fechas), Dar de baja y Borrar
  (administrador) en cada fila.
- Semilla: la DT de Tiro y Gimnasia (Julieta "Pochi" Novaretto) entra como DT de su plantel.

## Pantallas (administración, estilo de `frontend/DESIGN.md`)

- Riel: "Torneos" (después de Personas). Temporadas, Categorías y Sedes siguen como están. "Equipos" después de Torneos.
- `/$orgSlug/torneos`: lista; `/$orgSlug/torneos/$tournamentId`: detalle con pestañas **Reglamento · Equipos · Formato ·
  Fixture**. Cada pestaña es una ruta hija con su archivo (`routes/_layout/$orgSlug/torneos/$tournamentId/equipos.tsx`,
  `formato.tsx`, `fixture.tsx`, hoy con un "Próximamente"): cada tarea reemplaza el suyo sin tocar los de las otras. El
  encabezado y la barra de pestañas están en `$tournamentId.tsx` y `components/Tournaments/TournamentTabs.tsx`; el
  detalle del torneo sale de `tournamentQueryOptions` (`components/Tournaments/queries.ts`), ya cargado por la ficha.
- `/$orgSlug/equipos`: equipos de la organización y sus delegados.

## Formato y fixture (E3.6)

- Tablas: `stage`, `stage_group` (`group` es palabra reservada de SQL), `group_slot`, `round`, `matchup`, `game` y
  `game_referee`. Las claves de cupos, cruces, inscripciones y cuadros de origen van en cascada para poder borrar un
  cuadro, una fase o el torneo de una vez; los servicios frenan antes con un 409 lo que no se puede borrar suelto.
- `app/services/stages.py`: `get_stage`, `get_group` (404 si no es del torneo), `load_format(session, tournament)`
  (todo el formato en cuatro consultas, con `slot_label`, `slot_labels(group)` y `source_name`) y las validaciones de
  cupos. Además de lo del contrato: un equipo juega un solo cuadro por fase (los cuadros de una fase van en paralelo).
- `app/services/fixtures.py`: `has_fixture` / `ensure_no_fixture` (409: un cuadro con rondas o partidos no cambia su
  estructura), `fixture_public(session, group, slot_labels)` y `delete_fixture`. El armado de cada formato va en su
  propio módulo (E3.7 y E3.8), y sus rutas, junto a `GET`/`DELETE .../groups/{id}/fixture` (`api/routes/fixtures.py`).
- API: `/orgs/{org_slug}/tournaments/{tournament_id}/stages` (`PUT /order` reordena), `.../stages/{id}/groups`
  (crea un cuadro al final de la fase, con `slots` opcional: `registration_ids` en orden, o `source_group_id` +
  `from_position` + `to_position`; `PUT .../stages/{id}/groups/order` reordena los cuadros de la fase), `.../groups/{id}`
  y `.../groups/{id}/slots` (`POST` suma al final, `PUT /order`, `DELETE /{slot}`).
- Pantallas: la pestaña Formato está en `components/Formats/`; la de Fixture, en `components/Fixtures/`, muestra un
  cuadro por vez y monta `RoundRobinFixture.tsx` (E3.7) o `KnockoutFixture.tsx` (E3.8) con `FixtureViewProps`
  (`types.ts`). Las consultas cuelgan de `stagesKey` (`components/Formats/queries.ts`): invalidarla refresca el
  formato y los fixtures.

## Llaves de eliminación (E3.8)

- `app/services/knockout_fixture.py`: `generate` arma la llave con `build_knockout` y los cupos en orden de `seed`
  (una `Round` por ronda, un `Matchup` por cruce y los `Game` 1..`best_of` de cada serie, programados y sin asignar) y
  `fixture_public` completa la lectura de un cuadro de eliminación (el `GET .../fixture` la usa según el formato).
- API: `POST .../groups/{id}/fixture/knockout` (administrador). 409 si el cuadro no es de eliminación, tiene menos de
  2 cupos (4 con tercer puesto) o ya tiene fixture. `?regenerate=true` la vuelve a armar en la misma transacción; si
  algún partido tiene fecha, sede, árbitros o planillero, además `discard_assignments=true`.
- Lectura (campos con valor por defecto): `GamePublic.if_needed` (partidos de la serie posteriores a las victorias
  necesarias) y `RoundPublic.byes` (cupos que no juegan esa ronda: en eliminación, los que pasan directo la primera).
- Localía en una serie (`top_side_hosts(game_number, best_of)`, decidida por la liga en E3.12): el lado de arriba del
  cruce (el mejor ubicado) es local a 1 partido y, en las series, como en la NBA: al mejor de 3, 1-1-1 (local en el 1
  y el 3); al mejor de 5, 2-2-1 (en el 1, el 2 y el 5); al mejor de 7, 2-2-1-1-1 (en el 1, el 2, el 5 y el 7). Se
  calcula al leer: los partidos en los que el lado de arriba no es local invierten los lados del cruce.
- `?draw=true` sortea el orden de los cupos antes de armar la llave (ver E3.12). Solo con cupos de equipos: si alguno
  es la posición de otro cuadro, 409 (los cruces los define la tabla).
## Fixture todos contra todos (E3.7)

- `app/services/round_robin_fixture.py` y `api/routes/round_robin_fixtures.py`:
  `POST .../groups/{id}/fixture/round-robin` (administrador) arma las fechas ("Fecha N") y los partidos entre cupos
  (en orden de `seed`) con `round_robin(n, legs)`. 409 si el cuadro no es todos contra todos, si tiene menos de 2 cupos
  o si ya tiene fixture sin `?regenerate=true`. Regenerar exige que todos los partidos sigan programados, y si alguno
  tiene fecha, sede, árbitros o planillero, además `&discard_assignments=true`.
- `?draw=true` sortea el orden de los cupos, lo guarda y arma el fixture con él (ver E3.12). Con fixture, además
  `regenerate=true` (lo reemplaza), con las mismas reglas.
- `RoundPublic.byes`: los cupos con fecha libre de cada fecha (todos contra todos; en eliminación, vacío). Se calculan
  al leer en `fixture_public`.

## Programación de partidos (E3.9)

- Dominio puro `app/domain/scheduling.py`: la hora de la organización es la de Argentina (UTC−3 fijo, sin horario de
  verano; se guarda en UTC y se muestra en esa hora: `scheduled_at` sin zona se toma como hora de Argentina),
  `staggered_times` (el atajo de una fecha) y `find_conflicts` (avisos). **Duración estimada de un partido**:
  `cuartos × minutos de cada cuarto + 45` (`GAME_MARGIN_MINUTES`: entretiempo, minutos pedidos, reloj detenido y cambio
  de cancha), con el reglamento efectivo de su torneo; con FIBA da 85 minutos, así entran partidos cada hora y media.
  Dos partidos se pisan si uno empieza antes de que termine el otro.
- Avisos (`GamePublic.warnings`, no bloquean): la misma sede, un árbitro o un planillero en dos partidos que se pisan, y
  un equipo con dos partidos el mismo día (de Argentina). Se calculan al leer contra todos los partidos con día de la
  organización (de todos sus torneos), y los dos partidos reciben el aviso.
- `app/services/schedule.py` y `api/routes/games.py`:
  - `PATCH .../tournaments/{id}/games/{game_id}` (administrador): `scheduled_at`, `venue_id` (sede de la organización),
    `scorekeeper_user_id` (usuario con membresía `scorekeeper`) y `referee_ids` (`person_id` de personas con rol árbitro;
    hasta `MAX_REFEREES` = 3, sin repetir). Solo cambia lo que se manda; null (o `[]`) lo borra. Lo que no es de la
    organización: 422. Un partido de otra organización o de otro torneo: 404. Un partido finalizado o cerrado: 409.
  - `POST .../groups/{id}/rounds/{round_id}/schedule` (administrador): la fecha o ronda entera el mismo `day`, desde
    `start_time`, cada `interval_minutes` (0 a 720), en el orden en que se muestran, y en `venue_id` si se manda (sin
    sede, cada partido conserva la suya). No toca árbitros ni planillero.
  - `GET .../tournaments/{id}/games` (`date_from`, `date_to` en días de Argentina, ambos incluidos; `group_id`): los
    partidos de todos los cuadros por día y hora, los que no tienen día al final (con un rango, solo los que tienen día).
  - `GET /orgs/{slug}/games/mine`: los partidos donde el usuario es planillero o árbitro (por la persona que reclamó),
    con `my_roles`.
  - `GamePublic` suma `venue_name`, `scorekeeper_name`, `referees` (`person_id` + nombre) y `warnings`;
    `referee_ids` son `person_id` (como en el resto de la API). El fixture (`GET` y los `POST` que lo arman) los trae.
- Lo que no se borra con partidos asignados (409 con cuántos): una sede con partidos sin terminar; la membresía de
  planillero de quien planillea partidos sin terminar; el rol árbitro de quien arbitra partidos sin terminar; y una
  persona que arbitra (o arbitró) partidos no sale de la organización. Se eligió el 409 (y no quitar las asignaciones
  en silencio) para que ningún partido próximo quede sin sede, árbitro o planillero sin que el administrador lo vea.
  Los partidos terminados no frenan nada (al borrar la sede quedan sin sede). La fusión de personas mueve sus partidos.
- Pantallas: la pestaña Fixture tiene "Por cuadro · Por día". Por cuadro, cada partido muestra su programación ("Sin
  programar") y sus avisos, y el administrador la edita en un diálogo (`components/Games/GameScheduleDialog.tsx`);
  cada fecha o ronda tiene "Programar fecha" (`RoundScheduleDialog.tsx`). Por día (`Fixtures/FixtureByDay.tsx`), los
  partidos de todos los cuadros agrupados por día, con filtro de cuadro y de rango. En Inicio, "Tus partidos"
  (`Games/MyGames.tsx`) para árbitros y planilleros, con sus propias superposiciones.

## Series, orden de los cuadros y sorteo (E3.12)

Decisiones de la liga al cerrar la etapa:

- **Series**: los cruces de eliminación se juegan a 1 partido o al mejor de 3, 5 o 7, la misma cantidad en toda la llave
  (`best_of`, uno por cuadro). Se valida en la API (422) y en la base (`ck_group_best_of` y `ck_matchup_best_of`:
  `best_of IN (1, 3, 5, 7)`). La pantalla lo elige con "A 1 partido", "Al mejor de 3", "Al mejor de 5" o "Al mejor de 7"
  (por defecto, 1) y muestra la localía que corresponde.
- **Localía**: el mejor ubicado es local a 1 partido y, en las series, con el formato de la NBA (ver E3.8).
- **Orden de los cuadros**: `Group.order` (1..n en la fase, único y diferido como el de los cupos), con los existentes
  numerados por `created_at`. Un cuadro nuevo va al final; al borrar uno, los demás se renumeran. Es solo cómo se
  muestran (se juegan en paralelo): se reordenan aunque tengan fixture. En Formato, "Mover antes" y "Mover después" en
  el menú de cada cuadro.
- **Orden de los cupos de una llave**: es la siembra, y define quién cruza con quién ("El orden arma los cruces: 1-4 y
  2-3", en la tarjeta del cuadro). Con la llave armada no se mueven: se borra el fixture, se reordenan y se vuelve a
  armar.
- **Sorteo**: `POST .../fixture/round-robin?draw=true` y `.../fixture/knockout?draw=true` mezclan al azar los cupos
  (`fixtures.draw_slots`, con `draw_order`: independiente de cualquier orden anterior), guardan ese orden y arman el
  fixture con él. Con fixture, además `regenerate=true` (y `discard_assignments=true` si había asignaciones). En la
  llave solo se sortea con cupos de equipos. En la pantalla: "Sortear el orden" (todos contra todos) y "Sortear los
  cruces" (llave), con confirmación si ya hay fixture.

## Cierre de la etapa (E3.10)

- Aceptación: `backend/tests/api/routes/test_acceptance_liga_empresarial.py` arma los dos formatos de la Liga Empresarial
  solo por la API (el actual, con delegados, planteles y la Fecha 1 programada; y el anterior, de 8 equipos con dos copas
  de 4), y `frontend/tests/liga-empresarial.spec.ts` recorre el formato actual entero en la pantalla.
- El "hoy" del backend (alta en un plantel, edad de una persona) es el día de Argentina, no el de UTC: de noche, en UTC
  ya es mañana. La administración arranca en modo claro, como dice `frontend/DESIGN.md`.
- Queda para la etapa 4 (`grep -rn "TODO(E4" backend frontend/src`):
  - `services/fixtures.py`: no borrar el fixture de un cuadro con partidos jugados.
  - `services/knockout_fixture.py`: no regenerar la llave de un cuadro con partidos jugados.
  - `services/rosters.py`: no borrar del plantel a un jugador que ya jugó partidos del torneo (darlo de baja).
  - Además, lo que el contrato ya dejaba para la etapa 4: resolver los cupos de posición con la tabla, completar los
    cruces al avanzar (con `reseed_next_round` si el reacomodo es del mejor contra el peor) y los estados del partido
    después de `scheduled`. La localía de las series ya la decidió la liga (E3.12).
- Semilla de desarrollo (`backend/app/seed_demo.py`, adelanto de E4.7 pedido para el testing de la etapa): la
  Asociación de Ligas Comerciales con la Liga Empresarial DEMO, armada con los mismos endpoints que la pantalla. Los
  cruces de la Fase regular son los reales del Clausura 2026 Masters (el generador arma los suyos y la semilla los
  reemplaza); los resultados reales de las fechas 1 a 6 quedan en `RESULTS` hasta que exista su carga (TODO(E4.2)).
  Cómo correrla: `development.md`.

## Decisiones de cierre

Dudas que surgieron en la etapa y cómo quedaron. Las marcadas **a confirmar** necesitan la palabra de la liga; las
demás se tomaron por criterio (FIBA, reversibles y sin datos en juego) y se pueden cambiar.

| Tema | Decisión |
| --- | --- |
| Árbitros por partido | Hasta 3 (FIBA: crew chief y hasta dos umpires). |
| Mínimo para los líderes | Porcentaje de los partidos del equipo (50 %), para que sirva igual en torneos cortos y largos. |
| Topes del reglamento | Hasta 8 cuartos de hasta 20 minutos, suplementario de 1 a 10, alineación hasta 30, puntos de 0 a 10. |
| Un equipo por cuadro en cada fase | Se queda: los cuadros de una fase se juegan en paralelo. |
| Sede, planillero o árbitro con partidos sin terminar | 409: el administrador reasigna antes de borrar o quitar el rol. |
| Borrar un torneo con inscriptos, planteles o cuadros | En cascada, con confirmación. Con partidos jugados (etapa 4) se va a bloquear. |
| Baja de un jugador | Sin fechas futuras; volver a darlo de alta crea otra entrada. |
| Jugador en dos equipos del mismo torneo | No se permite: sin pases a mitad de torneo, aunque se haya dado de baja (decidido por la liga, E3.11). |
| Altas en el plantel | Hasta el día del primer partido de la fase de playoffs (la primera con eliminación); las bajas siguen (decidido por la liga, E3.11). |
| Alta pensada para el delegado | "Persona nueva" primero y abierta; la otra pestaña, "Ya jugó en la liga", sin los de otro equipo del torneo ni los activos del plantel (E3.16, pedido por la liga). |
| Cuerpo técnico en el plantel | Un DT y hasta 2 asistentes activos (FIBA anota 1 en la planilla; el segundo queda de reemplazo), sin camiseta y fuera de los conteos de jugadores (E3.16). |
| Cuerpo técnico y playoffs | Se cambia siempre, también en los playoffs: un equipo puede cambiar de DT. Sin pases, como los jugadores (E3.16). |
| Jugador que además dirige | Puede ser jugador y del cuerpo técnico del mismo plantel; no puede tener dos roles del cuerpo técnico a la vez (E3.16). **A confirmar** con la liga. |
| Cambiar de rol en el cuerpo técnico | No se edita: baja con un rol y alta con el otro, para que quede en el historial (E3.16). |
| Menor sin consentimiento | Aviso, no bloquea (decisión de cada organización). |
| Delegado | Gestiona el plantel de sus equipos; ve los demás en solo lectura; no edita los datos del equipo. |
| Reenviar una invitación | Botón "Reenviar" (E3.15, pedido por el dueño del producto): renueva el vencimiento y el link, y el anterior deja de servir; la invitación es la misma. También para las vencidas. Sin email, muestra el link nuevo. |
| Invitar al delegado desde el equipo | Atajo en el diálogo de delegados (E3.13): si ya es delegado de la organización, se asigna; si no, la invitación recuerda el equipo y al aceptarla queda asignado. A un miembro con otro rol también se lo invita (no se le suma el rol sin que acepte). |
| Regenerar el fixture | Da siempre el mismo (sale del orden de los cupos). Para otro orden, se reordenan los cupos en Formato o se sortea ("Sortear el orden": al azar, independiente del anterior). Decidido por la liga. |
| Orden de los cuadros de una fase | Se reordenan ("Mover antes" y "Mover después"); los nuevos van al final. Decidido por la liga. |
| Margen para los avisos de superposición | Tiempo de juego + el margen del reglamento (`schedule_margin_minutes`, 45 por defecto). La Liga Empresarial juega un partido por hora con cuartos de 8: usa 25. |
| Localía en series | El mejor ubicado de local a 1 partido; en series, como la NBA: 1-1-1, 2-2-1 y 2-2-1-1-1 (`top_side_hosts`). Decidido por la liga. |
| `best_of` | 1, 3, 5 o 7, uno por cuadro: toda la llave a la misma cantidad (también la final y el tercer puesto). Decidido por la liga. |
| "Tus partidos" | Muestra también los pasados; en la etapa 4, con los estados del partido, solo los próximos. |
