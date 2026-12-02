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

- Trabajan en `integracion`: abren un PR por tarea, y cuando el CI da verde lo mergean ahí. Una persona mergea
  `integracion` en `main`, que es lo que sube a producción.
- Como GitHub no deja proteger `main` en este plan, el deploy espera a los tests dentro del propio workflow.
- Los 2.000 minutos de Actions del plan no alcanzan para correr todo en cada PR. Los PRs a `integracion` corren solo
  backend, pre-commit y zizmor; el agente corre Playwright local en cada tarea. Playwright (en 2 partes) y Docker Compose
  corren en el PR de `integracion` a `main` y en el deploy. Un runner propio en la PC quedó descartado: la red de la
  notebook intercepta HTTPS (Zscaler) y los contenedores no confían en su certificado.

## Consecuencias

Cada PR de un agente trae su evidencia (tests, capturas, revisión contra el issue) y la persona revisa eso, no cada
línea. TLA+ verifica el diseño y no el código: si el código se separa del modelo, el modelo deja de proteger. Por eso
las pruebas de propiedades de la API repiten las acciones del modelo. Bombadil es pre-1.0 y su especificación puede
romperse al actualizarlo. Un PR a `integracion` puede romper Playwright sin que el CI lo vea; lo detecta el PR a `main`,
antes del deploy.

Investigación y fuentes: `docs/research/2026-12-software-factory.md`.
