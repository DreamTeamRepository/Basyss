# AGENTS.md · Basyss

Seguimiento y estadísticas de torneos de básquet, multi-organización. Parte de
[full-stack-fastapi-template](https://github.com/fastapi/full-stack-fastapi-template): FastAPI + SQLModel + Alembic +
Postgres en `backend/`, React + Vite + TanStack Router/Query en `frontend/`, emails en `packages/react-email/`.

## Antes de tocar el dominio

- `GLOSSARY.md` define el vocabulario (organización, torneo, partido, jugada, planilla, planillero). Usá esos términos en
  el código, la UI y las conversaciones; si un concepto nuevo no está, se suma al glosario primero.
- `docs/adr/` guarda las decisiones difíciles de revertir. Leelos antes de cambiar la arquitectura, y sumá uno cuando
  tomes una decisión de ese tipo.

## Agent skills

### Issue tracker

Issues de GitHub: un milestone por etapa del plan, un spec por etapa (`[EN] Spec: ...`) y tareas `[EN.M] ...` con sus
bloqueos. Para trabajar en paralelo, cada uno se asigna la tarea, abre una rama `eN.M-nombre` y un PR con
`Closes #<n>`. Ver `docs/agents/issue-tracker.md`.

### Triage labels

`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human` y `wontfix`, más `spec`. Ver
`docs/agents/triage-labels.md`.

### Domain docs

Un solo contexto: `GLOSSARY.md` y `docs/adr/` en la raíz. Ver `docs/agents/domain.md`.

## Comandos

- Frontend: pnpm (nunca npm, yarn ni bun; ver ADR 0001). Dependencias nuevas con versión exacta (`pnpm add -E`) y al
  menos 7 días publicadas (`minimumReleaseAge` en `pnpm-workspace.yaml`).
- Backend: uv, desde `backend/` (`uv sync`, `uv run fastapi dev`, `uv run bash scripts/test.sh`). Los tests usan su
  propia base (`<base>_test`, la recrean en cada corrida) y el CI exige 90 % de cobertura.
- Estructura del backend: modelos en `app/models/` (un archivo por área), lógica en `app/services/` (lanza los errores
  de `app/errors.py`, que `app/main.py` traduce a HTTP) y rutas finas en `app/api/routes/`.
- Después de cambiar modelos o rutas del backend, regenerá el cliente del frontend con `bash scripts/generate-client.sh`:
  `frontend/src/client/` es generado y no se edita a mano.
- Cambios en modelos de la base: siempre con una migración de Alembic.
- Cómo levantar todo: `development.md`.
- Producción: `https://basyss.phyros.net`. Cada push a `main` se deploya solo (`.github/workflows/deploy.yml`, ver
  `deployment.md`). El detalle del servidor, los accesos y los secretos está en el vault de Phyros
  (`PhyrosDocs/Proyectos/Basyss/Deploy y operacion.md`), no en este repo, que es público; no toques nada de los otros
  servicios de ese servidor.
- Windows: `scripts/generate-client.sh` termina con `pnpm lint`, que reescribe todos los archivos con CRLF. Corré los
  pasos a mano y formateá solo `frontend/src/client` (`pnpm exec biome format --write src/client`).

## Git

- Commits en español con Conventional Commits (`feat(deploy): ...`), con el porqué en el cuerpo.
- **Sin atribuciones a la IA** en ningún lado: ni en el código, ni en commits (`Co-Authored-By`, "Generated with..."),
  ni en PRs o issues.

## Convenciones

- Las reglas de juego y de clasificación son las de FIBA salvo que el reglamento del torneo diga otra cosa (ADR 0008).
  Ante la duda sobre una regla, la referencia es FIBA, no otra app.
- Las estadísticas salen de lo que registró el nivel de detalle de cada partido (ADR 0002). Las proyecciones
  (planilla, tabla, líderes) se reconstruyen desde cero y nunca se editan a mano.
- Las funciones que dependen del plan de la organización se consultan contra el plan, nunca con condiciones sueltas en
  las pantallas.
- Fotos y escudos van a DigitalOcean Spaces, no al disco del servidor. Las fotos de menores no se muestran en público.
- Todo dato de un torneo pertenece a una organización. Las rutas van bajo `/orgs/{org_slug}` y dependen de
  `OrgContextDep`, `require_org_roles(...)` o `require_feature(...)` (`app/api/deps.py`, ADR 0003); los servicios
  reciben la organización del contexto y nunca confían en un id de otra. Cada recurso nuevo lleva un test de acceso
  cruzado entre organizaciones (ver `tests/api/routes/test_organizations.py`).
- Las jugadas son append-only: nunca se editan ni se borran. Corregir es cargar una anulación o un reemplazo. Cada
  jugada lleva un ID generado en el dispositivo y crearla es idempotente (ADR 0004 y 0009).
- El código va en inglés y la interfaz en español rioplatense. Equivalencias con el glosario:

  | Glosario | Código |
  | --- | --- |
  | Organización · Plan · Membresía · Usuario | `Organization` · `Plan` · `Membership` · `User` |
  | Persona · Documento · Invitación · Fusión · Pedido de corrección | `Person` · `document_type`/`document_number` · `Invitation` · `PersonMerge` · `IdentityCorrection` |
  | Persona en la organización · Rol (jugador, entrenador, delegado, árbitro) · Consentimiento | `OrgPerson` · `OrgPersonRole` (`PersonRole`) · `guardian_consent_at` |
  | Temporada · Torneo · Categoría · Fase · Reglamento | `Season` · `Tournament` · `Category` · `Stage` · `Ruleset` |
  | Cuadro (todos contra todos · eliminación) · Fecha o ronda · Reacomodo · Tercer puesto · Sede | `Group` (`round_robin` · `knockout`; tabla `stage_group`) · `Round` · `Reseeding` · `third_place` · `Venue` |
  | Cupo · Cruce · Fecha libre | `GroupSlot` · `Matchup` · `RoundPublic.byes` |
  | Equipo · Jugador · Inscripción · Plantel | `Team` · `Player` · `Registration` · `Roster` |
  | Cuerpo técnico · DT · Asistente | `RosterRole` (staff) · `head_coach` · `assistant_coach` |
  | Partido · Alineación · Titulares · Jugada · Reloj de juego · Carga | `Game` · `Lineup` · `Starters` · `Play` · `GameClock` · `ScoringLease` |
  | Programado · En juego · Finalizado · Cerrado | `scheduled` · `live` · `final` · `closed` |
  | W.O. · Derrota por default · Nivel de detalle | `forfeit` · `default_loss` · `DetailLevel` (`play_by_play` · `box_score` · `result_only`) |
  | Planilla · Valoración · MVP · Tabla de posiciones · Líderes | `BoxScore` · `Efficiency` · `Mvp` · `Standings` · `Leaders` |
  | Administrador de la plataforma · Administrador | `PlatformAdmin` · `OrgAdmin` |
  | Planillero · Delegado · Entrenador · Árbitro | `Scorekeeper` · `Delegate` · `Coach` · `Referee` |
