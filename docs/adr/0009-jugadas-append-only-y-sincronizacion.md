# Jugadas append-only, al estilo FIBA LiveStats, y sincronización por lotes

Complementa los ADR 0002 (las jugadas como fuente de verdad) y 0004 (carga sin conexión).

- **Catálogo**: el de FIBA LiveStats: inicio y fin de período, salto entre dos, tiro (de 2 o 3, convertido o errado,
  con posición x/y opcional), libre (n de m, vinculado a su falta), rebote (ofensivo o defensivo, de jugador o de equipo),
  asistencia, tapa, robo, pérdida (de jugador o de equipo), falta (personal, técnica, antideportiva o descalificante,
  incluso al entrenador o al banco), falta recibida, cambio, tiempo muerto, titulares y anulación. Cada jugada puede
  tener etiquetas (contraataque, segunda oportunidad, después de pérdida, en la pintura).
- **Jugadas vinculadas**: la asistencia, la tapa, el rebote, el robo y la falta recibida son jugadas aparte que apuntan a
  la jugada que describen. El servidor valida el vínculo: por ejemplo, la asistencia va a un tiro convertido de un
  compañero; la tapa, a un tiro errado del rival.
- **Append-only**: una jugada nunca se edita ni se borra. Para corregir se carga una anulación, o una jugada que
  reemplaza a otra, guardando quién lo hizo y cuándo. Las proyecciones se reconstruyen repasando todas las jugadas, de
  forma determinística, y guardan la versión del cálculo que las generó.
- **Identidad y orden por separado**: la identidad es un UUIDv7 generado en el dispositivo, así que reenviar una jugada
  no la duplica. El orden de juego es período + reloj + una clave fraccional que permite insertar una jugada olvidada entre
  dos existentes. Nunca se ordena por la hora en que se cargó.
- **Titulares**: cada período empieza con una jugada de titulares. La pantalla no deja quedar con más o menos de cinco en
  cancha. Lo que no cierra se marca para que lo revise el planillero; nunca se corrige solo.
- **Convenciones de las estadísticas**:
  - Minutos y +/- por tramos con un quinteto fijo.
  - Los libres cuentan para el +/- del quinteto que estaba en cancha cuando se cometió la falta.
  - Posesiones según la definición de Oliver; eficiencia en puntos cada 100 posesiones.
- **Sincronización**:
  - En el dispositivo, una cola de salida en IndexedDB (Dexie), sin vencimiento y en orden de carga. No depende de
    Background Sync, que no existe en Safari/iPad.
  - El backend recibe lotes de jugadas de forma idempotente y devuelve un número de secuencia del servidor.
  - El público lee las novedades desde un cursor y recibe el aviso por SSE.
  - Un solo dispositivo tiene la carga del partido, con un permiso que vence y se puede pasar a otro.

## Consecuencias

La pantalla de la mesa tiene que hacer rápido lo que en papel es un solo trazo: "doble convertido → ¿asistencia? → tocás
al compañero" son dos jugadas. Reconstruir las proyecciones de un partido debe ser barato, porque es la forma normal de
corregir.

Referencias: nba_api, pbpstats, tbl-vision, livestore y raven (solo ideas, por la licencia). Detalles en
`docs/research/2026-11-referencias.md`.
