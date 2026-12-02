# Torneos con reglamento FIBA configurable, fases y cuadros

Las reglas de juego y de clasificación siguen el reglamento FIBA salvo que el torneo lo cambie explícitamente. El
reglamento de cada torneo guarda solo lo que difiere de FIBA: duración de cuartos y suplementarios, faltas, puntos por
resultado, jugadores por alineación (12 como FIBA por defecto, o una cantidad propia entre 1 y el total del plantel
del equipo; por ejemplo, los 20 inscriptos para una final) y mínimo de partidos para los líderes. Ese mínimo es un
**porcentaje** de los partidos del equipo del jugador (50 % por defecto, un valor de BasquetApp porque FIBA no lo fija) y
no una cantidad fija, para que sirva igual en un torneo de 6 fechas que en uno de 20.

Un torneo es una serie de fases, y cada fase tiene uno o más cuadros que se juegan en paralelo. Cada cuadro tiene su
formato:

- **Todos contra todos** (a una o dos ruedas): agrupa sus partidos en fechas y produce una tabla de posiciones. Sirve
  para la fase regular y para un triangular.
- **Eliminación**: cruces a un partido o al mejor de N, con reacomodo fijo o del mejor contra el peor, y partido por el
  tercer puesto opcional.

Los equipos de un cuadro son todos los inscriptos o un rango de posiciones de un cuadro anterior, definido como
"posición N de tal cuadro" antes de saber quiénes son. Así se arman los formatos comunes sin código especial: por
ejemplo, la Liga Empresarial 2026 jugó una fase regular de 7 equipos y después la Copa de Oro (1° a 4°, semis 1-4 y
2-3, final y tercer puesto) en paralelo con la Copa de Plata (5° a 7°, triangular).

- **Resultados especiales**: el W.O. da 20 a 0 y 0 puntos al ausente; la derrota por default da 1 punto, como
  cualquier derrota.
- **Desempate**: el del Apéndice D de FIBA, implementado de forma declarativa (con un reinicio cada vez que un equipo queda
  ubicado), y la tabla muestra con qué criterio quedó cada posición.
- **Valoración y MVP**: valoración FIBA, explicada en la página pública; el MVP del partido, de la fecha y del torneo sale
  automáticamente de ella.

## Cómo quedó en la implementación (etapa 3)

- **Cuadro**: en el código es `Group`, y su tabla es `stage_group` (`group` es palabra reservada de SQL).
- **Cupo** (`GroupSlot`): cada lugar de un cuadro, numerado de 1 a n. Es un equipo inscripto o "la posición N de tal
  cuadro" ("1° de Fase regular"); estos se resuelven en la etapa 4, con la tabla.
- **Un equipo juega un solo cuadro por fase**: los cuadros de una fase van en paralelo, así que el mismo equipo (o la
  misma posición de un cuadro anterior) no ocupa cupos en dos de ellos.
- **Fecha y ronda** (`Round`): la fecha de un todos contra todos ("Fecha 3") y la ronda de una eliminación
  ("Semifinal", "Final", "Tercer puesto") son la misma tabla. La fecha libre no es un partido: se calcula al leer.
- **Cruce** (`Matchup`): cada serie de una eliminación, con sus lados apuntando a un cupo o al ganador o perdedor de otro
  cruce ("Ganador del cruce 1"). Con reacomodo del mejor contra el peor, los lados de las rondas siguientes quedan vacíos
  hasta la etapa 4.
- **Series y localía** (decididas por la liga en E3.12): los cruces se juegan a 1 partido o al mejor de 3, 5 o 7, toda
  la llave igual. El mejor ubicado es local a un partido y, en las series, como en la NBA: 1-1-1, 2-2-1 y 2-2-1-1-1.
- **Programación**: la hora de la organización es la de Argentina (UTC−3 fijo); los partidos se guardan en UTC. La
  duración estimada de un partido (cuartos × minutos + 45) da los avisos de superposición, que avisan pero no bloquean.

La referencia para el desempate es CourtHive/competition-factory (MIT), y para los cupos de playoffs, evroon/bracket
(AGPL: solo la idea). Detalles en `docs/research/2026-11-referencias.md`.
