# Los premios se guardan; los demás logros se calculan al leer

Los premios de un torneo (MVP de cada partido, MVP de la fecha, equipo ideal de la fecha y el partido más parejo de
cada fecha, más si el torneo terminó) son una proyección más, como la tabla de posiciones y las estadísticas (ADR
0002): se guardan calculados, se rehacen en la misma transacción que cambia un partido terminado del torneo
(planilla, jugadas de un partido ya finalizado, estado, resultado o W.O., partidos del fixture) y `rebuild_standings`
los reconstruye desde cero. Los demás logros (récord personal, hito, racha, doble-doble y triple-doble) se calculan al
leer desde las planillas y los premios guardados, y el MVP del público también, porque su cierre depende de la hora y
no de una escritura.

Calcular los premios al leer obligaba a rehacer el fixture de cada torneo de cada jugador en cada página: con tres
torneos por persona, la página de un partido hacía unas 80 consultas, y el costo crecía con la historia (#262). Guardar
también los logros personales no tiene sentido: dependen de la carrera entera de la persona en otras organizaciones,
de su plan, de si la organización es de demo y de si la persona es menor, y mantenerlos al día obligaría a invalidar
entre organizaciones.

## Consecuencias

- Un torneo sin premios guardados muestra los logros sin premios: no hay un segundo camino que los calcule al leer. Se
  arregla con `rebuild_standings`.
- Las jugadas de un partido en vivo no rehacen los premios, porque un partido en vivo no cuenta para ellos.
- Una prueba con Hypothesis compara los premios guardados con los calculados desde cero, y otra cuenta las consultas
  de las páginas de logros: no pueden crecer con la cantidad de torneos.
