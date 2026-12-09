# Las jugadas son la fuente de verdad de las estadísticas

Cada partido tiene un nivel de detalle:

- **Jugada por jugada**: tiros, rebotes, asistencias, robos, pérdidas, tapas, faltas y cambios, con el cuarto y el tiempo
  de juego.
- **Planilla posterior**: los totales de cada jugador, cargados al terminar.
- **Solo resultado**: el marcador.

La fuente de verdad de un partido es lo que registró su nivel: sus jugadas o su planilla cargada. Siempre que se pueda,
se carga jugada por jugada. La planilla, la tabla de posiciones y los líderes son proyecciones que juntan los tres
niveles: se guardan calculadas, se actualizan en la misma transacción que cada cambio y se pueden reconstruir desde
cero. Nunca se editan a mano.

Así se puede corregir una jugada y recalcular todo, y obtener minutos, +/- y quintetos a partir de los cambios. Cada
estadística avanzada usa solo los partidos que la tienen: el +/- sale únicamente de los partidos jugada por jugada. Un
partido puede subir de nivel (por ejemplo, de solo resultado a planilla posterior) sin perder lo cargado.

## Opciones consideradas

- **Solo totales por jugador**: es más simple de cargar, pero no da minutos, +/- ni quintetos, y no permite corregir
  una jugada puntual.
- **Calcular en cada consulta**: no escala con el público mirando en vivo. Los logros personales sí se calculan al
  leer, sobre los premios guardados (ADR 0013).
