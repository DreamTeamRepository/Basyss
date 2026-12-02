--------------------------- MODULE CargaSinConexion ---------------------------
(***************************************************************************)
(* Modelo del protocolo de carga del partido (etapas 7 a 9, ADR 0004 y     *)
(* 0009), para revisar ANTES de programarlo (ADR 0011).                     *)
(*                                                                         *)
(* - Un solo dispositivo tiene la carga: un permiso con número (epoch) que  *)
(*   da el servidor, que vence y se puede pasar a otro.                     *)
(* - El dispositivo carga jugadas sin conexión: cada una con un id propio   *)
(*   (UUIDv7) y el epoch del permiso con que la cargó, en una cola de       *)
(*   salida.                                                               *)
(* - Manda la cola en lotes por una red que pierde, duplica y desordena.    *)
(* - El servidor acepta cada jugada una sola vez (idempotente), le da un    *)
(*   número de secuencia (el orden del log) y nunca la borra.               *)
(* - Una jugada cargada con un permiso que ya no es el vigente (el          *)
(*   dispositivo no se enteró de que venció o se pasó) se acepta igual y se *)
(*   marca para que la revise el planillero: nunca se corrige sola.         *)
(* - Las correcciones (anulación o reemplazo) son jugadas más del log, con  *)
(*   la jugada que corrigen. Las puede cargar otro dispositivo, con el      *)
(*   permiso, mientras el primero sigue sin conexión. Dos correcciones de   *)
(*   la misma jugada se aceptan las dos y la segunda queda marcada como     *)
(*   conflicto, que resuelve una persona (ADR 0004).                        *)
(* - El público lee el log desde un cursor, en orden.                       *)
(*                                                                         *)
(* Lo que se verifica está al final: invariantes y propiedades de vida.     *)
(***************************************************************************)
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS Devices,   \* las tablets de la mesa
          Plays,     \* ids de jugadas posibles (en el modelo, pocos)
          Fixes,     \* ids de correcciones posibles (anulan o reemplazan una jugada)
          MaxEpoch,  \* tope de permisos, para que el modelo sea finito
          NoOne,     \* nadie tiene el permiso
          None       \* una jugada no corrige a ninguna

ASSUME NoOne \notin Devices
ASSUME Plays \cap Fixes = {}
ASSUME None \notin Plays

VARIABLES
    epoch,     \* número del permiso vigente en el servidor (0 = nunca hubo)
    holder,    \* quién tiene el permiso vigente según el servidor
    held,      \* held[d]: el epoch que el dispositivo d cree tener (0 = ninguno)
    holderOf,  \* holderOf[e]: a quién se le dio el permiso e (fantasma, para verificar)
    created,   \* jugadas y correcciones cargadas (fantasma)
    outbox,    \* outbox[d]: lo de d todavía sin confirmar
    msgs,      \* lotes en la red: [dev, plays]; entregar no los saca (duplicados)
    log,       \* ids aceptados, en orden de secuencia del servidor
    flagged,   \* ids aceptados con un permiso que ya no era el vigente
    corrected, \* jugadas que ya tienen una corrección aceptada
    conflicts, \* correcciones de una jugada que ya estaba corregida
    cursor     \* hasta dónde leyó el público

vars == <<epoch, holder, held, holderOf, created, outbox, msgs, log, flagged,
          corrected, conflicts, cursor>>

Ids == Plays \cup Fixes
\* Una jugada (target = None) o una corrección de la jugada `target`.
Item == [id : Ids, dev : Devices, ep : 1..MaxEpoch, target : Plays \cup {None}]
IdsOf(S) == {r.id : r \in S}
LogIds == {log[i] : i \in 1..Len(log)}
TargetOf(i) == (CHOOSE r \in created : r.id = i).target

TypeOK ==
    /\ epoch \in 0..MaxEpoch
    /\ holder \in Devices \cup {NoOne}
    /\ held \in [Devices -> 0..MaxEpoch]
    /\ holderOf \in [1..MaxEpoch -> Devices \cup {NoOne}]
    /\ created \subseteq Item
    \* Sin enumerar SUBSET Item (son millones): se chequea cada elemento.
    /\ DOMAIN outbox = Devices /\ \A d \in Devices : outbox[d] \subseteq Item
    /\ \A m \in msgs : m.dev \in Devices /\ m.plays \subseteq Item
    /\ log \in Seq(Ids)
    /\ flagged \subseteq Ids
    /\ corrected \subseteq Plays
    /\ conflicts \subseteq Fixes
    /\ cursor \in 0..Len(log)

Init ==
    /\ epoch = 0
    /\ holder = NoOne
    /\ held = [d \in Devices |-> 0]
    /\ holderOf = [e \in 1..MaxEpoch |-> NoOne]
    /\ created = {}
    /\ outbox = [d \in Devices |-> {}]
    /\ msgs = {}
    /\ log = <<>>
    /\ flagged = {}
    /\ corrected = {}
    /\ conflicts = {}
    /\ cursor = 0

(* El servidor le da el permiso a d (nadie lo tiene: venció o se soltó). *)
Acquire(d) ==
    /\ holder = NoOne
    /\ epoch < MaxEpoch
    /\ epoch' = epoch + 1
    /\ holder' = d
    /\ held' = [held EXCEPT ![d] = epoch + 1]
    /\ holderOf' = [holderOf EXCEPT ![epoch + 1] = d]
    /\ UNCHANGED <<created, outbox, msgs, log, flagged, corrected, conflicts, cursor>>

(* El permiso vence, o el que lo tiene lo pasa (lo suelta). El dispositivo
   no se entera hasta que vuelve a hablar con el servidor. *)
Expire ==
    /\ holder # NoOne
    /\ holder' = NoOne
    /\ UNCHANGED <<epoch, held, holderOf, created, outbox, msgs, log, flagged,
                   corrected, conflicts, cursor>>

(* d carga, sin conexión, una jugada (target = None) o una corrección de una
   jugada que vio en el servidor, con el permiso que cree tener. *)
Load(d, i, t) ==
    /\ held[d] # 0
    /\ i \notin IdsOf(created)
    /\ IF i \in Plays THEN t = None ELSE t \in LogIds \cap Plays
    /\ LET r == [id |-> i, dev |-> d, ep |-> held[d], target |-> t] IN
         /\ created' = created \cup {r}
         /\ outbox' = [outbox EXCEPT ![d] = @ \cup {r}]
    /\ UNCHANGED <<epoch, holder, held, holderOf, msgs, log, flagged, corrected,
                   conflicts, cursor>>

(* d manda su cola entera (reintenta cuantas veces quiera). *)
Send(d) ==
    /\ outbox[d] # {}
    /\ msgs' = msgs \cup {[dev |-> d, plays |-> outbox[d]]}
    /\ UNCHANGED <<epoch, holder, held, holderOf, created, outbox, log, flagged,
                   corrected, conflicts, cursor>>

(* La red pierde un lote. *)
Lose(m) ==
    /\ m \in msgs
    /\ msgs' = msgs \ {m}
    /\ UNCHANGED <<epoch, holder, held, holderOf, created, outbox, log, flagged,
                   corrected, conflicts, cursor>>

(* El servidor procesa algo de un lote (puede llegar repetido). Lo acepta una
   sola vez; si su permiso ya no es el vigente, lo marca; si corrige una jugada
   ya corregida, lo marca como conflicto. *)
Accept(m, r) ==
    /\ m \in msgs
    /\ r \in m.plays
    /\ r.id \notin LogIds
    /\ log' = Append(log, r.id)
    /\ flagged' = IF r.ep = epoch /\ holder = r.dev THEN flagged ELSE flagged \cup {r.id}
    /\ corrected' = IF r.target = None THEN corrected ELSE corrected \cup {r.target}
    /\ conflicts' = IF r.target # None /\ r.target \in corrected
                      THEN conflicts \cup {r.id} ELSE conflicts
    /\ UNCHANGED <<epoch, holder, held, holderOf, created, outbox, msgs, cursor>>

(* La respuesta llega al dispositivo: saca de la cola lo que el servidor ya tiene
   y se entera de si sigue teniendo el permiso. *)
Ack(d) ==
    /\ \E r \in outbox[d] : r.id \in LogIds
    /\ outbox' = [outbox EXCEPT ![d] = {r \in @ : r.id \notin LogIds}]
    /\ held' = [held EXCEPT ![d] = IF holder = d THEN epoch ELSE 0]
    /\ UNCHANGED <<epoch, holder, holderOf, created, msgs, log, flagged, corrected,
                   conflicts, cursor>>

(* El público lee la novedad siguiente (SSE + cursor). *)
Read ==
    /\ cursor < Len(log)
    /\ cursor' = cursor + 1
    /\ UNCHANGED <<epoch, holder, held, holderOf, created, outbox, msgs, log, flagged,
                   corrected, conflicts>>

Next ==
    \/ \E d \in Devices : Acquire(d) \/ Send(d) \/ Ack(d)
    \/ \E d \in Devices, i \in Ids, t \in Plays \cup {None} : Load(d, i, t)
    \/ \E m \in msgs : Lose(m) \/ \E r \in m.plays : Accept(m, r)
    \/ Expire
    \/ Read

(* Equidad: los dispositivos reintentan, la red termina entregando lo que se
   reintenta (equidad fuerte), las respuestas llegan y el público lee. *)
Fairness ==
    /\ \A d \in Devices : WF_vars(Send(d)) /\ WF_vars(Ack(d))
    /\ \A d \in Devices : SF_vars(\E m \in msgs : m.dev = d /\ \E r \in m.plays : Accept(m, r))
    /\ WF_vars(Read)

Spec == Init /\ [][Next]_vars /\ Fairness

-----------------------------------------------------------------------------
(* Lo que tiene que valer siempre. *)

(* Reenviar no duplica: cada jugada está a lo sumo una vez en el log. *)
NoDuplicates == \A i, j \in 1..Len(log) : i # j => log[i] # log[j]

(* El servidor solo tiene lo que alguien cargó. *)
OnlyCreated == LogIds \subseteq IdsOf(created)

(* Todo se cargó con un permiso que el servidor le había dado a ese dispositivo
   (nadie carga con un permiso inventado). *)
LegitimateEpochs == \A r \in created : holderOf[r.ep] = r.dev

(* Un dispositivo nunca cree tener un permiso más nuevo que el vigente. *)
NoFutureEpochs == \A d \in Devices : held[d] <= epoch

(* El público nunca lee más allá de lo aceptado. *)
CursorInLog == cursor <= Len(log)

(* Una corrección siempre está después de la jugada que corrige: nunca se aplica a
   algo que el servidor no tiene, y la jugada corregida sigue en el log. *)
FixAfterTarget ==
    \A i \in 1..Len(log) : log[i] \in Fixes =>
        \E j \in 1..(i - 1) : log[j] = TargetOf(log[i])

(* Un conflicto es siempre la segunda corrección de la misma jugada. *)
ConflictIsSecondFix ==
    \A c \in conflicts : \E i, j \in 1..Len(log) :
        /\ i < j /\ log[j] = c /\ log[i] \in Fixes
        /\ TargetOf(log[i]) = TargetOf(c)

(* El log es append-only y las marcas (permiso vencido y conflicto) nunca se
   borran solas: las resuelve una persona con otra corrección. *)
AppendOnly == [][Len(log') >= Len(log) /\ SubSeq(log', 1, Len(log)) = log]_vars
MarksStay == [][flagged \subseteq flagged' /\ conflicts \subseteq conflicts']_vars

(* De vida: nada de lo cargado se pierde; tarde o temprano está en el servidor y
   el público lo ve. *)
NoPlayLost == \A i \in Ids : (i \in IdsOf(created)) ~> (i \in LogIds)
PublicSeesAll == \A i \in Ids : (i \in LogIds) ~> (\E k \in 1..cursor : log[k] = i)

=============================================================================
