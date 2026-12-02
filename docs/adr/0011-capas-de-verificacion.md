# Capas de verificación para que los agentes trabajen solos

Los agentes avanzan el plan sin supervisión, así que la confianza tiene que venir de chequeos y no de releer todo el
código. Cada corrección a un agente se convierte en un chequeo determinístico (lint o test). Encima de los tests de
siempre (pytest con 90 % de cobertura, acceso cruzado entre organizaciones y Playwright), sumamos tres capas, cada una
donde rinde:

- **Hypothesis** en el backend, para el dominio puro y las proyecciones: tabla y desempate FIBA, estadísticas que se
  reconstruyen igual desde cero, lotes idempotentes. Corre en cada PR con los tests de siempre.
- **Bombadil** sobre la interfaz, contra un `docker compose` descartable, todas las noches y sin bloquear PRs: es
  aleatorio y como chequeo obligatorio sería inestable. Empieza con sus propiedades de base y suma las del dominio en la
  mesa en vivo.
- **TLA+** solo para el protocolo de las etapas 7 a 9 (carga sin conexión, lotes, permiso de carga, cursor del
  público). El modelo se escribe y se revisa **antes** de programar esas etapas, y TLC lo verifica en CI cuando cambia
  `specs/`.

El flujo de trabajo de los agentes:

- Trabajan como las personas: una rama por etapa (`etapa-N`, creada desde `main`), un PR por tarea a esa rama, y
  antes de empezar se asignan el issue y revisan que no haya otra rama `eN.M-*` en el remoto. Mergean en `etapa-N` con
  el CI en verde; a `main` solo con permiso explícito. `etapa-N` se actualiza con `main` todos los días.
- Como GitHub no deja proteger `main` en este plan, el deploy espera a los tests dentro del propio workflow.
- El CI corre completo (backend, Playwright en 2 partes, Docker Compose) en todos los PRs. Un runner propio en la PC
  quedó descartado: la red de la notebook intercepta HTTPS (Zscaler) y los contenedores no confían en su certificado.

Historia: la primera noche los agentes trabajaron en una rama `integracion` aparte, con un CI sin Playwright para
ahorrar minutos. Salió mal por dos lados: duplicó trabajo con la rama `etapa-3` (la misma tarea hecha dos veces) y dejó
entrar una prueba de Playwright rota que recién se vio en el PR a `main`. Se retiró el 2026-12-02.

## Consecuencias

Cada PR de un agente trae su evidencia (tests, capturas, revisión contra el issue) y la persona revisa eso, no cada
línea. TLA+ verifica el diseño y no el código: si el código se separa del modelo, el modelo deja de proteger. Por eso
las pruebas de propiedades de la API repiten las acciones del modelo. Bombadil es pre-1.0 y su especificación puede
romperse al actualizarlo. Correr todo el CI en cada PR gasta más de los 2.000 minutos del plan si
hay muchas tareas: si no alcanza, se paga el excedente o se vuelve a evaluar un runner propio fuera de esa red.

Investigación y fuentes: `docs/research/2026-12-software-factory.md`.
