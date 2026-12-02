# Issue tracker: GitHub

Los specs y las tareas viven como issues de GitHub en `DreamTeamRepository/Basyss`. Todo se opera con el CLI `gh`.

## Cómo está organizado

- **Plan** (`[Plan] Spec: Basyss, etapas 0 a 10`): el spec general. Sus sub-issues son los specs de cada etapa.
- **Un milestone por etapa** (`Etapa N · Nombre`), con las etapas de `docs/plan-de-implementacion.md`. La descripción
  del milestone apunta a su spec.
- **Spec de la etapa** (`[EN] Spec: Nombre`, label `spec`): problema, solución, historias de usuario, decisiones,
  pruebas y alcance (formato de `/to-spec`). Sus sub-issues son las tareas de la etapa.
- **Tarea** (`[EN.M] Qué se hace`): una porción vertical que se puede integrar sola. El cuerpo tiene `## Parent`,
  `## What to build`, `## Blocked by` y `## Acceptance criteria`. Las dependencias también están cargadas como
  dependencias nativas de GitHub ("blocked by"), así que la UI muestra si una tarea está bloqueada.
- Etapas terminadas: tareas, spec y milestone cerrados.

Para sumar una tarea a una etapa: el número siguiente de esa etapa (`[E3.11] ...`), el milestone de la etapa, el label
de triage, sub-issue de su spec y sus dependencias.

## Trabajo en paralelo

- **Tomar una tarea**: elegir una abierta, sin bloqueos abiertos y sin asignar, y asignársela
  (`gh issue edit <n> --add-assignee @me`) antes de empezar. Así dos personas no toman la misma.
- **Ver qué se puede tomar**: `gh issue list --milestone "Etapa 3 · Torneos y fixture" --state open --search "no:assignee"`
  y descartar las que tengan bloqueos abiertos (`gh api repos/DreamTeamRepository/Basyss/issues/<n> --jq .issue_dependencies_summary.blocked_by`).
- **Rama**: una por tarea, `eN.M-nombre-corto` (por ejemplo, `e3.4-equipos`), desde la rama de la etapa actualizada.
- **PR**: a la rama de la etapa, con `Closes #<n>` en la descripción y el CI en verde antes del merge.
- **Una rama por etapa**: `etapa-N`, desde `main` cuando arranca la etapa. Las ramas de tarea salen de `etapa-N` y el
  PR va a `etapa-N` (no a `main`). `etapa-N` se actualiza con `main` todos los días. Cuando la etapa termina, una
  persona abre y mergea `etapa-N` → `main` (es lo que se deploya). El `Closes` cierra los issues recién ahí.
- **Agentes** (ADR 0011): las mismas reglas. Además, antes de empezar se asignan el issue y revisan que no exista una
  rama `eN.M-*` en el remoto; mergean en `etapa-N` con el CI en verde y nunca empujan ni mergean a `main` sin permiso.
- **Migraciones de Alembic**: si dos ramas suman migraciones, la segunda en mergearse actualiza su `down_revision` para
  que quede una sola cabeza (`alembic heads`).
- **Cliente del frontend**: generado. Ante un conflicto, no se resuelve a mano: se regenera con
  `bash scripts/generate-client.sh` después de mergear `main`.

## Comandos

- **Crear un issue**: `gh issue create --title "..." --milestone "..." --label ready-for-agent --body-file archivo.md`.
- **Leer un issue**: `gh issue view <n> --json number,title,body,labels,comments`.
- **Listar**: `gh issue list --state open --milestone "..." --json number,title,labels,assignees`.
- **Sub-issue**: `gh api -X POST repos/DreamTeamRepository/Basyss/issues/<padre>/sub_issues -F sub_issue_id=<id>`,
  donde `<id>` es el id de base de datos del hijo (`gh api repos/DreamTeamRepository/Basyss/issues/<n> --jq .id`).
- **Bloqueo**: `gh api -X POST repos/DreamTeamRepository/Basyss/issues/<bloqueada>/dependencies/blocked_by -F issue_id=<id del bloqueante>`.
- **Comentar**: `gh issue comment <n> --body "..."`.
- **Labels**: `gh issue edit <n> --add-label "..."` / `--remove-label "..."`.
- **Cerrar**: `gh issue close <n> --comment "..."` (o lo cierra el merge del PR con `Closes #<n>`).

## Pull requests como pedidos

**PRs as a request surface: no.**

## Cuando una skill dice "publicar en el issue tracker"

Crear un issue de GitHub con la convención de arriba.

## Cuando una skill dice "buscar el ticket"

Leerlo como en **Leer un issue**.
