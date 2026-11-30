# Referencias: basquetone y repositorios públicos (2026-11-30)

Investigación para fijar las bases de BasquetApp. Las estrellas y las fechas son del 2026-11-30.

## basquetone.com.ar (referencia funcional)

Las páginas vienen renderizadas en el servidor. No se pudo ver ninguna página de jugador.

- **Estructura**: una ruta por liga (`/liga-comercial`) → temporada (con el sponsor en el nombre) → copas armadas por
  posición en la tabla (Copa de Oro 1°–6°, Copa de Plata 7°–9°, Play-in 10°–11°) → fases (regular, play-in, cuartos,
  semis, final) → fechas.
- **Reacomodo en playoffs**: el 1° juega contra el peor clasificado.
- **Tabla**: PJ, PG, PP, PF, PC, Dif, Pts, Últimos 5. Puntos 2/1/0 (W.O.). Desempate entre dos equipos: el partido entre
  ellos; entre tres o más: una mini-tabla con esos partidos.
- **Partido**:
  - Sede con mapa, árbitros, fecha y hora, MVP del partido, resultado por cuarto.
  - Planilla: MIN, PTS, 2P, 3P, TL, REB, AST, ROB, TAP, PER, FAL, VAL, con el capitán marcado.
  - Jugada a jugada con filtros.
- **Estadísticas**: MVP del torneo, de la fase regular, de cada fecha y "más veces MVP del partido"; líderes con un
  mínimo de PJ; tabla de jugadores con promedios o totales.
- **VAL propia**: PTS + REB + AST + ROB + TAP − tiros errados − pérdidas, sin faltas.
- **Negocio**: fixture y tabla gratis; estadísticas y en vivo con prueba de 30 días.
- **Huecos**: sin página de jugador, sin categorías, sin temporadas anteriores navegables, sitemap vacío, calidad de
  datos despareja.

## Repositorios

No hay una app open source de planilla de básquet con reputación. Para la planilla, el modelo a seguir son los feeds
profesionales (NBA y FIBA LiveStats).

| Repo | ★ | Licencia | Qué tomar |
| --- | --- | --- | --- |
| [swar/nba_api](https://github.com/swar/nba_api) | 3910 | MIT | Feed en vivo de la NBA: identidad estable (`actionNumber`) separada de una clave de orden dispersa (`orderNumber`) para insertar correcciones; calificadores (`fastbreak`, `2ndchance`); x/y |
| [dblackrun/pbpstats](https://github.com/dblackrun/pbpstats) | 139 | MIT | Una clase por tipo de jugada; quinteto heredado entre jugadas; minutos por tramos; libres al quinteto del momento de la falta; posesiones; falla si faltan los titulares |
| [sportsdataverse/sportsdataverse-py](https://github.com/sportsdataverse/sportsdataverse-py) | 134 | MIT | Formato de FIBA LiveStats (`actionType`, `subType`, `qualifier[]`, `previousAction`) |
| [rberkkaratas/tbl-vision](https://github.com/rberkkaratas/tbl-vision) | 0 | MIT | Asistencia, tapa, robo y falta recibida como jugadas aparte que apuntan a otra; ordenar por tiempo de juego y no por orden de carga; tramos de quinteto; registrar inconsistencias, no corregirlas |
| [evroon/bracket](https://github.com/evroon/bracket) | 1763 | **AGPL: solo ideas** | Mismo stack; `Stage → StageItem → Round → Match`; cupos tentativos "posición N de tal fase"; puntos configurables por fase |
| [Drarig29/brackets-manager.js](https://github.com/Drarig29/brackets-manager.js) | 332 | MIT | Estados del partido; fecha libre (BYE) al crear la fase y walkover (forfeit) al cargar el resultado |
| [tournament-js/roundrobin](https://github.com/tournament-js/roundrobin) | 79 | MIT | Fixture todos contra todos con el método del círculo |
| [CourtHive/competition-factory](https://github.com/CourtHive/competition-factory) | 35 | MIT | Desempate FIBA (Apéndice D) declarativo, con reinicio cada vez que un equipo queda ubicado |
| [Zuluru/Zuluru3](https://github.com/Zuluru/Zuluru3) | 61 | **GPL: solo ideas** | Anti-patrón: desempatar con un comparador de a pares |
| [livestorejs/livestore](https://github.com/livestorejs/livestore) | 3768 | Apache-2.0 | Eventos como fuente de verdad; sincronización tipo git (traer antes de enviar, reacomodar lo pendiente); cursor + aviso |
| [actualbudget/actual](https://github.com/actualbudget/actual) | 30561 | MIT | Sincronización local-first en producción; detecta el desfase del reloj del dispositivo |
| [frappe/raven](https://github.com/frappe/raven) | 859 | **AGPL: solo ideas** | Cola de salida en Dexie (`sending`, `failed`, `rejected`) |
| [GoogleChrome/workbox](https://github.com/GoogleChrome/workbox) | 13067 | MIT | No depender de Background Sync (no existe en Safari/iOS); la cola vence a los 7 días por defecto |
| [rollerderby/scoreboard](https://github.com/rollerderby/scoreboard) | 194 | GPL-3 o Apache-2.0 | Consola de operador separada de las pantallas; exporta a la planilla oficial |
| [hinkelman/Shiny-Scorekeeper](https://github.com/hinkelman/Shiny-Scorekeeper) | 19 | MIT | Anti-patrón: contadores por jugador, sin minutos ni estadísticas por período |
