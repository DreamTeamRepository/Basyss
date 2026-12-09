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
- Medido con `backend/scripts/perf_logros.py` (#262) sobre la demo de cuatro temporadas, con una persona que tiene
  planilla en nueve torneos, en local (p50): los logros del partido pasaron de 145 consultas y 0,9 s a 12 y 0,14 s;
  los de la persona, de 143 y 1 s a 9 y 0,07 s; el resumen de temporada, de 194 y 1,3 s a 19 y 0,13 s, y los premios
  de la fecha, de 25 y 0,25 s a 20 y 0,09 s. El tope es de 20 consultas por pedido (`test_achievements_queries.py`
  corta el CI) y los tiempos se miden en `.github/workflows/perf-logros.yml` (a mano o con la etiqueta `rendimiento`).
- El ranking (E13.3) también se calcula al leer: cruza organizaciones y depende de la fecha (los últimos 12 meses
  corren sin que nadie cargue nada), y es una sola consulta que agrupa las planillas. Tiene su prueba que cuenta
  consultas.
