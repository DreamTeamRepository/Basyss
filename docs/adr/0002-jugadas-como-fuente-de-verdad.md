# Las jugadas son la fuente de verdad de las estadísticas

Cada partido se registra jugada por jugada (tiros, rebotes, asistencias, robos, pérdidas, tapas, faltas y cambios, con
el cuarto y el tiempo de juego). La planilla, la tabla de posiciones y los líderes se calculan a partir de las jugadas,
en lugar de cargar los totales por jugador al final del partido.

Así se puede corregir una jugada y recalcular todo, y obtener minutos, +/- y quintetos a partir de los cambios. El costo
es una carga en vivo más exigente para el planillero y más datos que procesar. Si se guardan totales calculados para
acelerar las lecturas, son un derivado que se puede reconstruir: nunca se editan a mano.
