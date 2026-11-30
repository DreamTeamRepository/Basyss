# Torneos con reglamento FIBA configurable, fases y cuadros

Las reglas de juego y de clasificación siguen el reglamento FIBA salvo que el torneo lo cambie explícitamente. El
reglamento de cada torneo guarda solo lo que difiere de FIBA: duración de cuartos y suplementarios, faltas, puntos por
resultado, jugadores por alineación (12 como FIBA por defecto, o una cantidad propia entre 1 y el total del plantel
del equipo; por ejemplo, los 20 inscriptos para una final) y mínimo de partidos para los líderes.

Un torneo es una serie de fases. Una fase de liga agrupa sus partidos en fechas y produce una tabla de posiciones; una
fase de playoffs tiene uno o más cuadros, cada uno armado con un rango de posiciones de la fase anterior (Copa de Oro,
Copa de Plata, Play-in) y con un reacomodo fijo o del mejor contra el peor. Los cupos se definen como "posición N de tal
fase" antes de saber quiénes son.

- **Resultados especiales**: el W.O. da 20 a 0 y 0 puntos al ausente; la derrota por default da 1 punto, como
  cualquier derrota.
- **Desempate**: el del Apéndice D de FIBA, implementado de forma declarativa (con un reinicio cada vez que un equipo queda
  ubicado), y la tabla muestra con qué criterio quedó cada posición.
- **Valoración y MVP**: valoración FIBA, explicada en la página pública; el MVP del partido, de la fecha y del torneo sale
  automáticamente de ella.

La referencia para el desempate es CourtHive/competition-factory (MIT), y para los cupos de playoffs, evroon/bracket
(AGPL: solo la idea). Detalles en `docs/research/2026-11-referencias.md`.
