# BasquetApp

Seguimiento y estadísticas de torneos de básquet: cada organización arma sus torneos, la mesa de control carga los
partidos jugada por jugada y el público consulta resultados, planillas, tablas y líderes.

## Organización y competencia

**Organización**:
La entidad que organiza torneos (una liga, una asociación, un club) y es dueña de todos sus datos.
_Evitar_: tenant, cliente, cuenta

**Temporada**:
El período en que una organización agrupa sus torneos, por ejemplo 2027.
_Evitar_: año, ciclo

**Torneo**:
Una competencia de una organización dentro de una temporada, para una categoría, con equipos inscriptos, un reglamento
y una o más fases. Ejemplo: Apertura 2027 U17 masculino.
_Evitar_: campeonato, copa, liga (cuando se habla de la competencia)

**Categoría**:
La división de un torneo por edad, nivel y rama, por ejemplo U13 femenino o Primera masculino.
_Evitar_: división, serie

**Fase**:
Una etapa de un torneo con su propio formato: de liga (todos contra todos) o de playoffs (cruces eliminatorios).
_Evitar_: etapa, instancia, ronda

**Reglamento**:
Las reglas de juego y de puntuación de un torneo: duración de cuartos y suplementarios, límites de faltas y puntos por
resultado en la tabla. Por defecto, el de FIBA.
_Evitar_: configuración, reglas

**Equipo**:
Un conjunto de jugadores de una organización que puede competir en varios torneos.
_Evitar_: club, franquicia

**Jugador**:
Una persona de una organización que juega al básquet. Conserva su historial entre torneos y equipos.
_Evitar_: atleta, deportista

**Inscripción**:
El alta de un equipo en un torneo, o de un jugador en el plantel de un equipo para un torneo, con fecha de alta y de baja.
_Evitar_: registro, alta, fichaje

**Plantel**:
Los jugadores inscriptos en un equipo para un torneo.
_Evitar_: roster, lista de buena fe

**Partido**:
Un encuentro entre dos equipos dentro de una fase de un torneo. Pasa por cuatro estados: programado, en juego,
finalizado y cerrado.
_Evitar_: juego, encuentro, match

**Partido finalizado**:
Un partido terminado en la cancha. Ya cuenta para la tabla y los líderes, y el planillero todavía puede corregir
jugadas.
_Evitar_: terminado, jugado

**Partido cerrado**:
Un partido cuyo resultado confirmó el administrador. Desde ahí solo el administrador corrige jugadas, y cada corrección
queda registrada.
_Evitar_: homologado, aprobado, oficializado

**Carga**:
El derecho de un único dispositivo a registrar las jugadas de un partido. Se puede pasar a otro dispositivo.
_Evitar_: sesión, control

**Reloj de juego**:
El tiempo que queda en el cuarto, que el planillero arranca y frena como en la mesa. Cada jugada toma el tiempo del reloj.
_Evitar_: cronómetro, tiempo

## Carga y estadísticas

**Jugada**:
Un hecho del partido con su cuarto y su tiempo de juego: un tiro (convertido o errado), un rebote, una asistencia, un
robo, una pérdida, una tapa, una falta o un cambio. Es la fuente de verdad de todas las estadísticas.
_Evitar_: evento, acción, play

**Planilla**:
Las estadísticas de cada jugador y de cada equipo en un partido, con el formato de la planilla FIBA. Se calcula a partir
de las jugadas.
_Evitar_: box score, acta, estadística del partido

**Tabla de posiciones**:
El orden de los equipos de un torneo según sus resultados.
_Evitar_: standings, clasificación

**Líderes**:
Los jugadores con mejores números de un torneo en cada estadística.
_Evitar_: rankings, top

## Usuarios y roles

**Membresía**:
El vínculo de un usuario con una organización y el rol que cumple en ella. Un usuario puede tener membresías en varias
organizaciones, con un rol distinto en cada una.
_Evitar_: pertenencia, acceso

**Administrador de la plataforma**:
Quien gestiona las organizaciones de BasquetApp, por encima de todas ellas.
_Evitar_: superusuario, root

**Administrador**:
Quien gestiona los torneos, equipos y usuarios de una organización.
_Evitar_: admin, organizador

**Planillero**:
Quien carga las jugadas de un partido desde la mesa de control.
_Evitar_: anotador, mesa, operador

**Delegado**:
Quien representa a un equipo ante la organización e inscribe a su plantel. Puede no ser el entrenador.
_Evitar_: representante, responsable

**Entrenador**:
Quien dirige un equipo en los partidos.
_Evitar_: coach, DT

**Público**:
Cualquier persona que consulta resultados, planillas, tablas y líderes sin iniciar sesión.
_Evitar_: visitante, invitado
