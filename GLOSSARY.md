# Basyss

Seguimiento y estadísticas de torneos de básquet: cada organización arma sus torneos, la mesa de control carga los
partidos y el público consulta resultados, planillas, tablas y líderes. Las reglas de juego y de clasificación siguen
el reglamento FIBA salvo que el torneo diga otra cosa.

## Organización y competencia

**Organización**:
La entidad que organiza torneos (una liga, una asociación, un club) y es dueña de todos sus datos.
_Evitar_: tenant, cliente, cuenta

**Organización de demo**:
Una organización con datos de ejemplo, marcada por el administrador de la plataforma. Sus datos no cuentan para el
ranking ni para la carrera de nadie fuera de ella.
_Evitar_: sandbox, organización de prueba

**Plan**:
El conjunto de funciones que tiene habilitadas una organización.
_Evitar_: suscripción, licencia

**Temporada**:
El período en que una organización agrupa sus torneos, por ejemplo 2027.
_Evitar_: año, ciclo

**Torneo**:
Una competencia de una organización dentro de una temporada, para una categoría, con equipos inscriptos, un reglamento
y una o más fases. Ejemplo: Apertura 2027 U17 masculino.
_Evitar_: campeonato, liga (cuando se habla de la competencia)

**Categoría**:
La división de un torneo por edad, nivel y rama, por ejemplo U13 femenino o Primera masculino.
_Evitar_: división, serie

**Reglamento**:
Las reglas de juego y de clasificación de un torneo: duración de cuartos y suplementarios, límites de faltas, puntos
por resultado, desempates, jugadores por partido y mínimo de partidos para los líderes. Parte del de FIBA y solo cambia
lo que el torneo decide.
_Evitar_: configuración, reglas

**Fase**:
Una etapa de un torneo, formada por uno o más cuadros que se juegan en paralelo. Ejemplo: la fase regular (un cuadro
con todos los equipos) y la fase final (Copa de Oro y Copa de Plata).
_Evitar_: etapa, instancia, ronda

**Cuadro**:
Un grupo de equipos dentro de una fase, con su propio formato: todos contra todos (a una o dos ruedas, como un
triangular) o eliminación (con partido por el tercer puesto opcional). Sus equipos son todos los inscriptos o un rango
de posiciones de un cuadro anterior, por ejemplo Copa de Oro (1° a 4°) y Copa de Plata (5° a 7°).
_Evitar_: llave, bracket, grupo, zona, copa (como término del sistema)

**Fecha**:
Un grupo de partidos de un cuadro todos contra todos que se juegan en la misma vuelta, por ejemplo "Fecha 7".
_Evitar_: jornada, ronda

**Fecha libre**:
La fecha en que un equipo de un cuadro todos contra todos con cantidad impar de equipos no juega. No es un partido.
_Evitar_: bye, descanso

**Ronda**:
Un grupo de cruces de un cuadro de eliminación que se juegan en la misma instancia: semifinal, final, tercer puesto.
_Evitar_: fecha (en eliminación), instancia, fase

**Cupo**:
Un lugar numerado de un cuadro (1, 2, 3…), que ocupa un equipo inscripto o una posición de un cuadro anterior, por
ejemplo "1° de Fase regular", hasta que ese cuadro termine.
_Evitar_: slot, plaza, seed

**Cruce**:
Una serie entre dos lados de un cuadro de eliminación, a un partido o al mejor de 3, 5 o 7 (todos los cruces del cuadro
igual). Cada lado es un cupo o el ganador o el perdedor de otro cruce, por ejemplo "Ganador del cruce 1". El mejor
ubicado es local a un partido y, en una serie, como en la NBA (al mejor de 7, en el 1, el 2, el 5 y el 7).
_Evitar_: llave (para un cruce), matchup, serie (como término del sistema)

**Sorteo**:
El orden de los cupos de un cuadro elegido al azar, sin tener en cuenta el anterior, para armar su fixture. En un cuadro
de eliminación solo se sortea si todos sus cupos son equipos: las posiciones de otro cuadro las ordena la tabla.
_Evitar_: random, mezcla

**Reacomodo**:
La regla que define los cruces de la ronda siguiente de un cuadro de eliminación: fija desde el principio o el mejor
clasificado contra el peor.
_Evitar_: reseeding, re-sembrado

**Partido por el tercer puesto**:
El partido opcional de un cuadro de eliminación entre los perdedores de las semifinales.
_Evitar_: tercer lugar, consuelo

**Equipo**:
Un conjunto de jugadores de una organización que puede competir en varios torneos.
_Evitar_: club, franquicia

**Jugador**:
Una persona en su rol de jugador dentro de una organización. Si juega en dos organizaciones, es un jugador en cada
una, pero sigue siendo la misma persona.
_Evitar_: atleta, deportista, ficha

**Escudo**:
La imagen que identifica a un equipo, con sus dos colores.
_Evitar_: logo, insignia

**Inscripción**:
El alta de un equipo en un torneo, o de un jugador en el plantel de un equipo para un torneo, con fecha de alta y de baja.
_Evitar_: registro, alta, fichaje

**Plantel**:
Los jugadores y el cuerpo técnico inscriptos en un equipo para un torneo. Se suman jugadores hasta que empiezan los
playoffs (el día del primer partido de la primera fase con un cuadro de eliminación); las bajas siguen abiertas y el
cuerpo técnico se cambia siempre.
_Evitar_: roster, lista de buena fe

**Cuerpo técnico**:
El DT y los asistentes de un equipo en un torneo, cargados en su plantel. No llevan camiseta ni cuentan como
jugadores, y se pueden cambiar en cualquier momento del torneo, también en los playoffs. Quien juega puede además ser
del cuerpo técnico de su equipo.
_Evitar_: staff, comando técnico

**DT**:
El entrenador principal de un equipo en un torneo: a lo sumo uno activo en cada plantel. Es el entrenador de la
planilla FIBA.
_Evitar_: head coach, director técnico (en la interfaz)

**Asistente**:
Quien ayuda al DT en el banco: hasta dos activos en cada plantel (FIBA anota uno en la planilla).
_Evitar_: ayudante, segundo entrenador, AC

**Pase**:
Que un jugador, o alguien del cuerpo técnico, pase de un equipo a otro dentro del mismo torneo. No se permite: quien
estuvo en el plantel de un equipo de un torneo, con cualquier rol y aunque se haya dado de baja, no entra en el de
otro equipo de ese torneo.
_Evitar_: transferencia, traspaso

**Sede**:
Una cancha donde la organización programa partidos, con su dirección.
_Evitar_: estadio, gimnasio, cancha (como término del sistema)

## Partido

**Partido**:
Un encuentro entre dos equipos dentro de una fase de un torneo, con fecha y hora, sede, árbitros y planillero. Pasa por
cuatro estados: programado, en juego, finalizado y cerrado.
_Evitar_: juego, encuentro, match

**Partido finalizado**:
Un partido terminado en la cancha. Ya cuenta para la tabla y los líderes, y el planillero todavía puede corregirlo.
_Evitar_: terminado, jugado

**Partido cerrado**:
Un partido cuyo resultado confirmó el administrador. Desde ahí solo el administrador lo corrige, y cada corrección
queda registrada.
_Evitar_: homologado, aprobado, oficializado

**W.O.**:
El resultado de un partido en el que un equipo no se presentó. Se registra como FIBA: 20 a 0 y 0 puntos en la tabla para
el ausente. No suma estadísticas para nadie.
_Evitar_: walkover, forfeit, no presentado

**Derrota por default**:
El resultado de un partido que un equipo pierde por quedarse sin jugadores en cancha. Según FIBA da 1 punto en la tabla,
como cualquier derrota.
_Evitar_: abandono

**Nivel de detalle**:
Cuánto se registró de un partido: jugada por jugada, planilla posterior o solo resultado. Un partido puede subir de
nivel.
_Evitar_: modo de carga, tipo de partido

**Alineación**:
Los jugadores de cada equipo que van a un partido, tomados de su plantel, con los titulares, el capitán y el
entrenador. El máximo lo fija el reglamento: 12 como FIBA (por defecto), o la cantidad que elija el torneo, que puede
llegar a todo el plantel del equipo.
_Evitar_: lista, convocados, planilla (para la lista previa)

**Titulares**:
Los cinco jugadores de cada equipo que empiezan un período en cancha.
_Evitar_: quinteto inicial, iniciales

**Carga**:
El derecho de un único dispositivo a registrar las jugadas de un partido. Se puede pasar a otro dispositivo.
_Evitar_: sesión, control

**Reloj de juego**:
El tiempo que queda en el cuarto, que el planillero arranca y frena como en la mesa. Cada jugada toma el tiempo del
reloj.
_Evitar_: cronómetro, tiempo

## Estadísticas

**Jugada**:
Un hecho del partido con su cuarto y su tiempo de juego: un tiro (convertido o errado), un rebote, una asistencia, un
robo, una pérdida, una tapa, una falta o un cambio. Una jugada cargada no se edita ni se borra.
_Evitar_: evento, acción, play

**Jugada vinculada**:
Una jugada que describe a otra: la asistencia o la tapa de un tiro, el rebote de un tiro errado, el robo de una pérdida,
la falta recibida de una falta.
_Evitar_: sub-jugada, detalle

**Anulación**:
Una jugada que deja sin efecto a otra cargada por error. Corregir es anular y, si hace falta, cargar la jugada correcta.
_Evitar_: borrado, edición, deshacer

**Etiqueta**:
Un dato opcional que califica una jugada: contraataque, segunda oportunidad, después de pérdida, en la pintura.
_Evitar_: tag, calificador

**Quinteto**:
Los cinco jugadores de un equipo que están juntos en cancha durante un tramo del partido.
_Evitar_: formación, lineup

**Ráfaga**:
Los puntos seguidos de un equipo sin que anote el rival, por ejemplo una ráfaga de 11-0.
_Evitar_: parcial (se confunde con los parciales por cuarto), corrida, run

**Posesión**:
Un tramo en que un equipo tiene la pelota, según la definición de Oliver: un rebote ofensivo no abre una posesión
nueva.
_Evitar_: ataque, ofensiva

**Planilla**:
Las estadísticas de cada jugador y de cada equipo en un partido, con el formato de la planilla FIBA. Sale de las jugadas
o, si el partido tiene planilla posterior, de los totales cargados.
_Evitar_: box score, acta, estadística del partido

**Valoración**:
La eficiencia de un jugador según FIBA: puntos + rebotes + asistencias + robos + tapas + faltas recibidas − tiros
errados − pérdidas − faltas cometidas.
_Evitar_: VAL (fuera de la planilla), eficiencia, rating

**MVP**:
El jugador con mayor valoración de un partido, de una fecha o de un torneo.
_Evitar_: figura, jugador del partido

**MVP del público**:
El jugador que eligió el público con sus votos al terminar un partido. No reemplaza al MVP.
_Evitar_: figura del público, voto popular

**Tabla de posiciones**:
El orden de los equipos de un cuadro todos contra todos según sus resultados, desempatado según FIBA, con el criterio
que definió cada posición.
_Evitar_: standings, clasificación

**Líderes**:
Los jugadores con mejores números de un torneo en cada estadística, entre los que alcanzan el mínimo de partidos del
reglamento.
_Evitar_: rankings, top

**Ranking**:
El orden de los jugadores mayores de una categoría de ranking por su valoración promedio en los últimos 12 meses,
sumando todas las organizaciones de una ciudad o una provincia, entre los que alcanzan un mínimo de partidos.
_Evitar_: leaderboard, tabla de jugadores

**Categoría de ranking**:
La categoría de la plataforma que junta las categorías equivalentes de distintas organizaciones para comparar a sus
jugadores, por ejemplo Maxi +35 masculino. Cada organización dice a cuál corresponde cada una de sus categorías.
_Evitar_: categoría general, división

**Ciudad**:
La localidad donde está una organización, según el listado oficial de localidades de Argentina, con su provincia.
_Evitar_: zona, localidad (en la interfaz), municipio

## Reconocimiento

**Logro**:
Un hecho que Basyss le reconoce a una persona a partir de sus planillas: un récord personal, un hito de carrera, una
racha o un premio.
_Evitar_: insignia, badge, medalla

**Premio**:
Un logro que sale de comparar a una persona con los demás jugadores de un partido o de una fecha: el MVP del partido,
el MVP de la fecha, el equipo ideal de la fecha o el MVP del público. Los demás logros salen solo de la carrera de la
persona.
_Evitar_: distinción, galardón

**Récord personal**:
El mejor número de una persona en una estadística en un partido, sumando todas sus organizaciones.
_Evitar_: career high, marca personal

**Racha**:
Los partidos seguidos de una persona que cumplen una condición, por ejemplo 10 puntos o más.
_Evitar_: streak, seguidilla

**Equipo ideal de la fecha**:
Los cinco jugadores con mayor valoración de una fecha de un torneo.
_Evitar_: quinteto de la fecha, equipo de la semana

## Difusión

**Placa**:
La imagen para redes que Basyss arma con los datos de un partido, un torneo o un jugador.
_Evitar_: flyer, gráfico, story, card

**Sponsor**:
La marca que acompaña un torneo y aparece en sus placas.
_Evitar_: auspiciante, patrocinador, publicidad

## Personas

**Persona**:
Un ser humano, que existe una sola vez en toda la plataforma y se identifica por su documento. Puede ser jugador,
entrenador, delegado o árbitro en una o más organizaciones.
_Evitar_: perfil, individuo, ficha

**Documento**:
El tipo y número de identificación de una persona (DNI, pasaporte u otro). Es obligatorio para toda persona y nunca
se muestra en público.
_Evitar_: DNI (como nombre genérico), identificación

**Perfil de carrera**:
Las estadísticas de una persona sumando todas las organizaciones y torneos en los que jugó, en su link propio. Quien
reclamó a la persona puede ocultarlo.
_Evitar_: historial, trayectoria

**Link propio**:
La dirección corta y estable del perfil de carrera de una persona mayor (`/j/nombre-apellido`). No cambia aunque la
persona cambie de equipo u organización.
_Evitar_: URL, slug (en la interfaz), usuario

**Menor**:
Una persona menor de 18 años. En público se muestra con nombre e inicial del apellido, sin fecha de nacimiento, sin
foto y sin perfil de carrera.
_Evitar_: juvenil, chico

**Consentimiento**:
La constancia, registrada por la organización con su fecha, de que el padre, la madre o el tutor de un menor autorizó
su inscripción.
_Evitar_: autorización, permiso

**Invitación**:
El link o código que una organización envía para que un usuario se sume con un rol o se vincule con su persona. Es la
única forma de reclamar una persona. La de delegado puede traer el equipo: al aceptarla, queda como su delegado.
_Evitar_: reclamo, solicitud

**Fusión**:
La unión de dos personas que resultaron ser el mismo ser humano. Todo lo de ambas pasa a una sola y queda registrado
quién la hizo.
_Evitar_: merge, unificación

**Pedido de corrección**:
El pedido de una organización para cambiar datos de identidad de una persona que ya no puede editar. Lo aprueba o
rechaza el administrador de la plataforma.
_Evitar_: reclamo, ticket

## Usuarios y roles

**Usuario**:
Una cuenta para iniciar sesión. Puede estar vinculada a una persona.
_Evitar_: cuenta, login

**Membresía**:
El vínculo de un usuario con una organización en un rol. Un usuario puede tener varias membresías en la misma
organización (por ejemplo, delegado y jugador) y en varias organizaciones.
_Evitar_: pertenencia, acceso

**Administrador de la plataforma**:
Quien gestiona las organizaciones de Basyss, por encima de todas ellas.
_Evitar_: superusuario, root

**Administrador**:
Quien gestiona los torneos, equipos y usuarios de una organización.
_Evitar_: admin, organizador

**Planillero**:
Quien carga un partido desde la mesa de control.
_Evitar_: anotador, mesa, operador

**Delegado**:
Quien representa a un equipo ante la organización e inscribe a su plantel. Puede no ser el entrenador.
_Evitar_: representante, responsable

**Entrenador**:
Una persona en su rol de entrenador dentro de una organización. En cada torneo, es DT o asistente del cuerpo técnico
de un equipo.
_Evitar_: coach

**Árbitro**:
Una persona que dirige partidos de una organización.
_Evitar_: juez, referí

**Público**:
Cualquier persona que consulta resultados, planillas, tablas y líderes sin iniciar sesión.
_Evitar_: visitante, invitado
