# Plan de implementación

Etapas en orden. Cada una deja la app funcionando, con tests, y se puede mostrar. Las decisiones de fondo están en
`docs/adr/` y el vocabulario en `GLOSSARY.md`; este plan solo ordena el trabajo.

Reglas para todas las etapas:

- Cada etapa es un milestone de GitHub con su spec (`[EN] Spec: ...`) y sus tareas (`[EN.M] ...`); ver
  `docs/agents/issue-tracker.md`.
- Una rama por tarea (`eN.M-nombre`) y un PR a `main` con `Closes #<n>`. Se integra con build, lint y tests en verde
  y la aprobación de un revisor. Las etapas 0 a 2 se hicieron con una rama por etapa (`etapa-N-nombre`).
- Cada recurso de una organización lleva su test de acceso cruzado (ADR 0003).
- Después de cambiar modelos o rutas: migración de Alembic y cliente del frontend regenerado.
- Las pantallas se escriben en español rioplatense desde el primer día.
- Si una etapa obliga a cambiar una decisión, primero se actualiza el ADR.

## Organización piloto

**Liga Empresarial de Básquet**. Se juega en la cancha de Sociedad Sportiva Devoto (SSD), en Devoto, Córdoba.

La última edición terminó el 24/11/2026, con 7 equipos:
- **Fase regular**: todos contra todos.
- **Copa de Oro (1° a 4°)**: semifinales 1-4 y 2-3, final y partido por el tercer puesto.
- **Copa de Plata (5° a 7°)**: triangular.

Antes eran 8 equipos, con la Copa de Plata igual a la de Oro.

| Puesto final | Equipo (sigla) |
| --- | --- |
| 1 | Maxikiosco Tato (MKT) |
| 2 | Tiro y Gimnasia (TyG) |
| 3 | Río Uruguay Seguros (RUS) |
| 4 | Aberturas Martoglio |
| 5 | MSCar |
| 6 | Balcap |
| 7 | RN19 |

### Semilla de desarrollo

A partir de la etapa 4, el entorno de desarrollo arranca con esta liga cargada: la sede, los 7 equipos, el torneo con su
formato y planteles de jugadores inventados.

- **Resultados aleatorios en cada arranque**: los marcadores (y, desde la etapa 6, las planillas) son aleatorios y
  cambian cada vez que se reinicia el sistema. Los ganadores de cada partido se eligen de modo que se reproduzcan los
  puestos finales reales.
- **Solo en desarrollo**: la semilla borra y vuelve a crear los datos de la organización piloto. Nunca corre en
  producción.
- **Datos inventados**: los nombres de jugadores, documentos y fotos son inventados y no corresponden a nadie real.

## Etapa 0 · Limpieza del template

Sacar lo que el template trae de ejemplo y preparar el terreno.

- Borrar "Items" en todas sus capas: modelo, rutas, tests, migración nueva, pantallas, tests E2E y cliente.
- Cerrar el registro abierto (`/signup`): los usuarios entran por invitación (etapa 1).
- Nombre del proyecto, título, logo provisorio y pantallas del template (login, recuperar contraseña, ajustes)
  traducidas al español.
- `development.md` con el camino que usamos hoy: Postgres y Mailpit instalados en Windows, sin Docker.
- Repo en GitHub y CI corriendo (tests del backend, lint y pre-commit).

**Terminada cuando**: no queda rastro de Items, `/signup` no existe y el CI está en verde.

## Etapa 1 · Organizaciones, planes y acceso

La columna vertebral multi-organización (ADR 0003 y 0005).

- `Organization` (con slug), `Plan` (las funciones que habilita; todos gratis) y `Membership` (usuario + organización
  + rol).
- El superusuario del template pasa a ser el administrador de la plataforma, que crea organizaciones.
- La dependencia de FastAPI que resuelve la organización desde el slug de la ruta y el rol del usuario. Es el único
  camino de acceso a los datos de una organización.
- Invitaciones por email (Mailpit en desarrollo) para sumar usuarios con un rol.
- Frontend: rutas `/<organización>/...`, selector de organización y pantalla de miembros e invitaciones.

**Terminada cuando**: dos organizaciones de prueba no ven nada la una de la otra (con tests), y un usuario invitado
entra con el rol correcto.

## Etapa 2 · Personas

La persona única (ADR 0006).

- `Person` con su documento obligatorio y único para los jugadores. Al cargar un documento que ya existe, se vincula a
  esa persona sin mostrar los datos que cargó otra organización.
- Jugador, entrenador, delegado y árbitro como roles de una persona dentro de una organización.
- Menores: fecha de nacimiento, consentimiento con fecha y las reglas de lo que se muestra en público.
- Fotos: almacenamiento con una interfaz común (`app/core/storage.py`) y disco local en desarrollo. La implementación
  para DigitalOcean Spaces va en la etapa 5, junto con el deploy.
- Reclamar una persona por invitación, y fusión de duplicados (solo el administrador de la plataforma) con registro.
- Reglas de quién edita los datos de identidad.

**Terminada cuando**: la misma persona cargada por dos organizaciones queda como una sola, cada organización ve solo
lo suyo, y una fusión mueve todo sin perder nada.

## Etapa 3 · Torneos y fixture

La estructura de la competencia (ADR 0008).

- `Season`, `Category`, `Tournament` y `Ruleset`: los valores FIBA por defecto y solo lo que cambia cada torneo,
  incluido el máximo de la alineación (12, o la cantidad elegida hasta el total del plantel).
- Equipos, inscripción de equipos en torneos y planteles con fecha de alta y de baja (los carga el delegado).
- Sedes.
- Fases con uno o más cuadros: todos contra todos (una o dos ruedas, generador de fixture con el método del círculo y
  fecha libre) o eliminación (cruces a uno o al mejor de N, reacomodo, tercer puesto opcional). Cupos del tipo
  "posición N de tal cuadro".
- Programación de partidos: fecha y hora, sede, árbitros y planillero.

**Terminada cuando**: se pueden armar, de punta a punta, los dos formatos de la Liga Empresarial: el actual (7
equipos; Copa de Oro 1° a 4° con semis, final y tercer puesto; Copa de Plata 5° a 7° en triangular) y el anterior (8
equipos, con Copa de Oro y Copa de Plata de 4 equipos cada una).

## Etapa 4 · Resultados y tabla de posiciones

El primer nivel de detalle: solo resultado (ADR 0002).

- Estados del partido (programado → en juego → finalizado → cerrado), con el cierre a cargo del administrador y el
  registro de las correcciones.
- Carga del resultado, con parciales por cuarto opcionales; W.O. y derrota por default según FIBA.
- La tabla de posiciones como proyección que se puede reconstruir, con el desempate del Apéndice D de FIBA y el
  criterio que definió cada posición. Tests con los casos del apéndice.
- Los playoffs avanzan solos: se completan los cupos, con el reacomodo de cada cuadro.
- Páginas públicas v1: inicio de la organización, fixture, tabla y partido (resultado).
- Semilla de desarrollo de la organización piloto (ver "Semilla de desarrollo").

**Terminada cuando**: un torneo completo se juega cargando solo resultados, y la tabla y los cuadros coinciden con un
caso resuelto a mano.

## Etapa 5 · Primer deploy

La organización piloto en producción con lo que ya hay.

- En el droplet de CharyssBackend, con Docker Compose detrás de su Nginx, en `basyss.phyros.net` (ADR 0007 y 0010).
- Imágenes construidas en GitHub Actions y publicadas en GHCR (no hace falta Docker local), deploy por SSH con
  `deploy.yml`. Detalle en `deployment.md`.
- Backups diarios de Postgres, Spaces para los archivos, secretos fuera del repo.
- Vista previa para WhatsApp (Open Graph) en las páginas públicas.

**Terminada cuando**: la organización piloto tiene su fixture y su tabla publicados en phyros.net y se pueden compartir
por WhatsApp con vista previa.

## Etapa 6 · Planilla posterior, líderes y jugadores

El segundo nivel de detalle.

- Alineación del partido: jugadores, titulares, capitán y entrenador, con el máximo del reglamento.
- Carga de la planilla al terminar: los totales de cada jugador. Un partido puede subir de nivel desde "solo
  resultado".
- Proyecciones de estadísticas por partido, torneo y organización; valoración FIBA; MVP del partido, de la fecha y del
  torneo; líderes con el mínimo de partidos del reglamento.
- Públicas: planilla del partido, líderes, página de equipo y página de jugador (diferencial frente a basquetone).
- La semilla de desarrollo suma alineaciones y planillas aleatorias para todos los partidos.

**Terminada cuando**: los líderes y la valoración de un torneo coinciden con un cálculo a mano sobre planillas de
prueba.

## Etapa 7 · Mesa en vivo (con conexión)

El tercer nivel de detalle, primero con conexión (ADR 0009).

- `Play` append-only con el catálogo de FIBA LiveStats, jugadas vinculadas, etiquetas y posición x/y opcional.
- Identidad UUIDv7 del dispositivo, orden por período + reloj + clave fraccional, anulaciones y reemplazos.
- Titulares de cada período, reloj de juego y carga de un solo dispositivo.
- Proyecciones a partir de las jugadas: planilla, minutos, +/-, quintetos, posesiones y eficiencia, con el comando para
  reconstruir.
- Pantalla `/mesa` pensada para tablet: un gesto por jugada ("doble convertido → ¿asistencia?").

**Terminada cuando**: un partido real cargado en la mesa da la misma planilla que la planilla en papel de ese partido.

## Etapa 8 · Sin conexión

La mesa funciona sin red (ADR 0004 y 0009).

- PWA instalable para `/mesa`, con la cola de salida en IndexedDB (Dexie), sin vencimiento y sin Background Sync.
- Endpoint por lotes idempotente con número de secuencia del servidor; reloj de juego en el dispositivo.
- Traspaso de la carga a otro dispositivo, con un permiso que vence.

**Terminada cuando**: un partido cargado con el wifi cortado a la mitad termina completo y sin jugadas duplicadas.

## Etapa 9 · En vivo para el público

- SSE con LISTEN/NOTIFY de Postgres y lectura de novedades desde un cursor.
- Página "En vivo" y jugada a jugada con filtros (solo tantos, por cuarto).

**Terminada cuando**: alguien siguiendo el partido desde el celular ve cada jugada en segundos, con el backend
corriendo en varios procesos.

## Etapa 10 · Diferenciales

- Perfil de carrera entre organizaciones (solo mayores).
- Estadísticas avanzadas públicas: quintetos y eficiencia.
- Sitemap por organización.
- Temporadas anteriores navegables.
- Funciones habilitadas según el plan de cada organización.
- Mapa de tiros, aprovechando la posición x/y que ya se guarda.

## Etapas 11 a 15 · El jugador

Salen de la investigación de competencia del 6/12/2026: BuzzerLive ya hace placas y ficha de jugador dentro de cada
asociación. Basyss se diferencia por la identidad del jugador que cruza ligas (persona única, ADR 0006): carrera,
logros y ranking en todas las organizaciones. Las placas son el canal para que eso se vea. Segmento: adultos no
federados (ligas comerciales, empresariales y maxi). Paga solo la organización; el jugador y el público, nada.

## Etapa 11 · Placas

- Organización de demo: sus datos no cuentan para el ranking ni para la carrera de nadie fuera de ella.
- Colores y escudo del equipo; sponsor del torneo, según el plan.
- Semilla de demo con tres organizaciones de la zona y jugadores en común.
- Placas armadas en el navegador (ADR 0012), en historia y post: resultado, línea del jugador, tabla, líderes y previa
  de la fecha. Las comparte cualquiera desde las páginas públicas; nunca una placa individual de un menor.

**Terminada cuando**: desde el celular, cualquiera comparte la placa de un partido de la demo a una historia de
Instagram, con los colores de los equipos y el sponsor del torneo.

## Etapa 12 · Reconocimiento

- Logros como proyección que se reconstruye desde las planillas: récord personal, primer doble-doble y triple-doble,
  hitos de carrera, rachas, MVP del partido, MVP de la fecha y equipo ideal de la fecha. Cruzan organizaciones; solo
  mayores.
- Placas del logro y de la fecha.
- MVP del público, votado sin cuenta.
- Resumen de temporada.

**Terminada cuando**: corregir una planilla de la demo hace aparecer o desaparecer el logro que corresponde, en el
perfil y en su placa.

## Etapa 13 · Identidad y ranking

- Ciudad y provincia de la organización.
- Perfil de carrera con link propio (`/j/<nombre-apellido>`).
- Ranking por categoría y zona, con ventana de 12 meses y mínimo de partidos.
- Quien reclama su perfil puede ocultarlo; favoritos guardados en el dispositivo.

**Terminada cuando**: un jugador de la demo que juega en dos organizaciones tiene un solo link con su carrera, sus
logros y su lugar en el ranking de su zona.

## Etapa 14 · El partido como transmisión

- Marcador con los colores de los equipos, reloj y faltas, según el nivel de detalle del partido.
- Desarrollo del partido y ráfagas (jugada a jugada); MVP en vivo.
- Compartir y agregar al calendario.

**Terminada cuando**: alguien que no está en la cancha entiende cómo viene el partido sin bajar de la primera pantalla.

## Etapa 15 · Mesa

- Prueba cronometrada de la mesa de hoy contra una de dos toques grandes, con un planillero real; se cambia solo si
  gana.
- Modo práctica (todo en el dispositivo) y firma del árbitro opcional según el reglamento.

**Terminada cuando**: un planillero nuevo aprende la mesa en el modo práctica sin publicar nada, y la mesa que queda
es la más rápida de la prueba.
