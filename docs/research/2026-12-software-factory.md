# Software factory: agentes que trabajan solos y cómo confiar en lo que hacen (2026-12-01)

Investigación para decidir cómo dejar agentes avanzando el plan sin supervisión (de noche) sin perder robustez. Las
versiones y las fechas son del 2026-12-01. La decisión que salió de acá está en el ADR 0011.

## De dónde sale la idea: "All Code Is Slop (Except Mine)"

Charla de Lauren Tan ("Potato") en AI Engineer Code, 2026-11-11
([transcripción](https://agents.conffab.com/aie-code-26/live/keynotes/sessions/1794420600.md)). Lo que cuenta de su
equipo:

- **Cada corrección a un agente se vuelve un chequeo determinístico** (una regla de lint con un mensaje que explica la
  causa, un test) o se elimina con mejor diseño. Los comentarios "no hagas X" no sirven: no se pueden hacer cumplir.
- **La revisión de código pasa a ser revisar evidencia**: videos, capturas, diagramas y verificación formal. "La mayor
  parte de mis tokens van a verificación".
- **Verificación en capas**:
  - en tiempo de ejecución: el agente corre la app y la usa (Chrome DevTools), con un "mapa de funciones" que da
    vocabulario común;
  - formal: **TLA+** para verificar los flujos importantes (notificaciones entre varios dispositivos) y Lean para
    algoritmos puntuales;
  - pruebas de propiedades sobre la interfaz con **Bombadil**, que ya les encontró bugs.
- `pstack` es su plugin de skills (incluye `statechart`, para dibujar máquinas de estado desde el punto de vista del
  usuario).
- **La advertencia principal**: antes de armar una fábrica, el ciclo de todos los días tiene que producir código bueno.
  "Si tu ciclo interno produce basura, automatizarlo produce más basura".

## Bombadil

[antithesishq/bombadil](https://github.com/antithesishq/bombadil), MIT, de Antithesis. Sucesor de Quickstrom (Oskar
Wickström, [anuncio](https://wickstrom.tech/2026-01-28-there-and-back-again-from-quickstrom-to-bombadil.html)).

- **Qué hace**: pruebas de propiedades (fuzzing) para interfaces web. En un ciclo: lee el estado del navegador, chequea
  las propiedades, elige una acción al azar (clic, escribir, volver, recargar) y espera el próximo evento. Cuando una
  propiedad falla, achica el caso (`bombadil browser shrink`) y deja una traza que se mira con `bombadil browser inspect`.
- **Especificación**: un módulo TypeScript que exporta propiedades y generadores de acciones. Lógica temporal lineal:
  `always`, `eventually`, `next`, `now`. Ejemplo: "si aparece un error, en algún momento desaparece".
- **Propiedades de base**: sin excepciones sin capturar, sin promesas rechazadas sin manejar, sin errores en la consola,
  sin respuestas 4xx o 5xx.
- **Estado**: v0.8.0 (2026-11-19), pre-1.0. Su autor lo presentó en enero de 2026 "en su infancia": la API de las
  especificaciones puede cambiar.
- **Plataformas**: binarios para macOS y Linux, imagen de Docker y paquete npm. **No hay binario para Windows**: en esta
  máquina va por Docker o en CI con `antithesishq/bombadil-action@v2`.
- **Cosas a tener en cuenta en Basyss**:
  - El token va en `localStorage`, así que `--cookie` no alcanza: el login es una acción propia de la especificación.
  - Carga datos al azar: solo contra un entorno descartable (`docker compose`), nunca contra producción.
  - No reemplaza a Playwright: Playwright cubre recorridos conocidos (regresión); Bombadil busca lo que nadie pensó.
  - Rinde más en la mesa en vivo (etapa 7): "siempre hay 5 en cancha por equipo", "el marcador es la suma de las
    jugadas", "el reloj nunca queda negativo".
  - Es aleatorio: como chequeo obligatorio en los PRs sería inestable. Va como corrida nocturna.

## TLA+

[tlaplus/tlaplus](https://github.com/tlaplus/tlaplus). Hoy lo mantiene la TLA+ Foundation; la página de descarga de
Microsoft (id 52467) es el paquete viejo de 2013.

- **Qué hace**: se describe el diseño (estados y acciones) y el verificador de modelos (TLC) recorre todos los estados
  posibles buscando una violación de las invariantes ("nunca pasa X") o de las propiedades de vida ("en algún momento
  pasa Y").
- **Versiones**: v1.7.4 (2024-08) es la última estable; v1.8.0 salió el 2026-12-01 como prerelease. Necesita Java 11 o
  más. Para editar: la extensión `tlaplus.vscode-ide`, que trae TLC.
- **Qué verifica y qué no**: verifica el **diseño**, no el código. El riesgo es que diseño y código se separen; se
  mitiga con pruebas de propiedades sobre la API real que repitan las acciones del modelo.
- **Dónde rinde en Basyss**: el protocolo de las etapas 7 a 9 (ADR 0004 y 0009): la cola de salida sin conexión, los
  lotes idempotentes, el número de secuencia del servidor, el permiso de carga que vence y se traspasa, la corrección
  desde otro dispositivo mientras el primero estaba sin conexión y el cursor del público. Es un protocolo distribuido
  chico, el caso típico. Para los ABM no vale la pena.

## Hypothesis

[HypothesisWorks/hypothesis](https://github.com/HypothesisWorks/hypothesis): pruebas de propiedades en Python, estable
desde hace años. Genera datos, achica el caso que falla y lo guarda para repetirlo. Tiene pruebas con estado
(`RuleBasedStateMachine`). Antithesis tiene además Hegel, un motor de pruebas de propiedades para varios lenguajes; para
el backend en Python, Hypothesis es lo estándar.

En Basyss rinde en el dominio puro y en las proyecciones:

- el desempate FIBA (Apéndice D) y la tabla;
- reconstruir las estadísticas desde cero da lo mismo que calcularlas jugada a jugada;
- mandar un lote de jugadas dos veces da lo mismo que mandarlo una vez;
- el orden de juego no depende del orden de carga.

## Restricciones del repo que cambian el armado

- **GitHub no deja proteger `main`**: la organización está en el plan free y el repo es privado. La API de protección de
  ramas y la de rulesets responden "Upgrade to GitHub Pro or make this repository public". El freno tiene que estar en
  el workflow (el deploy espera a los tests) y en la máquina del agente.
- **Minutos de Actions**: 2.000 por mes en un repo privado. Un push a un PR consumía entre 25 y 30 minutos (Playwright
  en 4 partes más backend, docker compose, pre-commit y zizmor). Un runner propio no consume minutos, pero en la
  notebook no se pudo: la red intercepta HTTPS con Zscaler y dentro de los contenedores falla la verificación de
  certificados (`curl: (60)`), así que también fallarían los `docker compose build` del CI.
