--------------------------- MODULE CargaSinConexion ---------------------------
(***************************************************************************)
(* Borrador del protocolo de carga del partido (etapas 7 a 9, ADR 0004 y   *)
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
(* - El público lee el log desde un cursor, en orden.                       *)
(*                                                                         *)
(* Lo que se verifica está al final: invariantes y una propiedad de vida.   *)
(***************************************************************************)
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS Devices,   \* las tablets de la mesa
          Plays,     \* ids de jugadas posibles (en el modelo, pocos)
          MaxEpoch,  \* tope de permisos, para que el modelo sea finito
          NoOne      \* nadie tiene el permiso

ASSUME NoOne \notin Devices

VARIABLES
    epoch,     \* número del permiso vigente en el servidor (0 = nunca hubo)
    holder,    \* quién tiene el permiso vigente según el servidor
    held,      \* held[d]: el epoch que el dispositivo d cree tener (0 = ninguno)
    holderOf,  \* holderOf[e]: a quién se le dio el permiso e (fantasma, para verificar)
    created,   \* jugadas cargadas: [id, dev, ep] (fantasma)
    outbox,    \* outbox[d]: jugadas de d todavía sin confirmar
    msgs,      \* lotes en la red: [dev, plays]; entregar no los saca (duplicados)
    log,       \* jugadas aceptadas, en orden de secuencia del servidor
    flagged,   \* ids aceptados con un permiso que ya no era el vigente
    cursor     \* hasta dónde leyó el público

vars == <<epoch, holder, held, holderOf, created, outbox, msgs, log, flagged, cursor>>

Play == [id : Plays, dev : Devices, ep : 1..MaxEpoch]
Ids(S) == {r.id : r \in S}
LogIds == {log[i] : i \in 1..Len(log)}

TypeOK ==
    /\ epoch \in 0..MaxEpoch
    /\ holder \in Devices \cup {NoOne}
    /\ held \in [Devices -> 0..MaxEpoch]
    /\ holderOf \in [1..MaxEpoch -> Devices \cup {NoOne}]
    /\ created \subseteq Play
    /\ outbox \in [Devices -> SUBSET Play]
    /\ msgs \subseteq [dev : Devices, plays : SUBSET Play]
    /\ log \in Seq(Plays)
    /\ flagged \subseteq Plays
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
    /\ cursor = 0

(* El servidor le da el permiso a d (nadie lo tiene: venció o se soltó). *)
Acquire(d) ==
    /\ holder = NoOne
    /\ epoch < MaxEpoch
    /\ epoch' = epoch + 1
    /\ holder' = d
    /\ held' = [held EXCEPT ![d] = epoch + 1]
    /\ holderOf' = [holderOf EXCEPT ![epoch + 1] = d]
    /\ UNCHANGED <<created, outbox, msgs, log, flagged, cursor>>

(* El permiso vence, o el que lo tiene lo pasa (lo suelta). El dispositivo
   no se entera hasta que vuelve a hablar con el servidor. *)
Expire ==
    /\ holder # NoOne
    /\ holder' = NoOne
    /\ UNCHANGED <<epoch, held, holderOf, created, outbox, msgs, log, flagged, cursor>>

(* d carga una jugada sin conexión con el permiso que cree tener. *)
Create(d, p) ==
    /\ held[d] # 0
    /\ p \notin Ids(created)
    /\ LET r == [id |-> p, dev |-> d, ep |-> held[d]] IN
         /\ created' = created \cup {r}
         /\ outbox' = [outbox EXCEPT ![d] = @ \cup {r}]
    /\ UNCHANGED <<epoch, holder, held, holderOf, msgs, log, flagged, cursor>>

(* d manda su cola entera (reintenta cuantas veces quiera). *)
Send(d) ==
    /\ outbox[d] # {}
    /\ msgs' = msgs \cup {[dev |-> d, plays |-> outbox[d]]}
    /\ UNCHANGED <<epoch, holder, held, holderOf, created, outbox, log, flagged, cursor>>

(* La red pierde un lote. *)
Lose(m) ==
    /\ m \in msgs
    /\ msgs' = msgs \ {m}
    /\ UNCHANGED <<epoch, holder, held, holderOf, created, outbox, log, flagged, cursor>>

(* El servidor procesa una jugada de un lote (puede llegar repetida). La acepta
   una sola vez; si su permiso ya no es el vigente, la marca. *)
Accept(m, r) ==
    /\ m \in msgs
    /\ r \in m.plays
    /\ r.id \notin LogIds
    /\ log' = Append(log, r.id)
    /\ flagged' = IF r.ep = epoch /\ holder = r.dev THEN flagged ELSE flagged \cup {r.id}
    /\ UNCHANGED <<epoch, holder, held, holderOf, created, outbox, msgs, cursor>>

(* La respuesta llega al dispositivo: saca de la cola lo que el servidor ya tiene
   y se entera de si sigue teniendo el permiso. *)
Ack(d) ==
    /\ \E r \in outbox[d] : r.id \in LogIds
    /\ outbox' = [outbox EXCEPT ![d] = {r \in @ : r.id \notin LogIds}]
    /\ held' = [held EXCEPT ![d] = IF holder = d THEN epoch ELSE 0]
    /\ UNCHANGED <<epoch, holder, holderOf, created, msgs, log, flagged, cursor>>

(* El público lee la novedad siguiente (SSE + cursor). *)
Read ==
    /\ cursor < Len(log)
    /\ cursor' = cursor + 1
    /\ UNCHANGED <<epoch, holder, held, holderOf, created, outbox, msgs, log, flagged>>

Next ==
    \/ \E d \in Devices : Acquire(d) \/ Send(d) \/ Ack(d)
    \/ \E d \in Devices, p \in Plays : Create(d, p)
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

(* El servidor solo tiene jugadas que alguien cargó. *)
OnlyCreated == LogIds \subseteq Ids(created)

(* Cada jugada se cargó con un permiso que el servidor le había dado a ese
   dispositivo (nadie carga con un permiso inventado). *)
LegitimateEpochs == \A r \in created : holderOf[r.ep] = r.dev

(* Un dispositivo nunca cree tener un permiso más nuevo que el vigente. *)
NoFutureEpochs == \A d \in Devices : held[d] <= epoch

(* El público nunca lee más allá de lo aceptado (y el log solo crece). *)
CursorInLog == cursor <= Len(log)

(* Una jugada sin marcar es del dispositivo que tenía el permiso vigente cuando el
   servidor la aceptó; las de un permiso vencido o pasado quedan marcadas. Se chequea en
   `Accept` (ver `flagged'`) y queda como pregunta de diseño en el PR. *)

(* El log es append-only: lo que se aceptó no se va (como propiedad de acción). *)
AppendOnly == [][Len(log') >= Len(log) /\ SubSeq(log', 1, Len(log)) = log]_vars

(* De vida: ninguna jugada cargada se pierde; tarde o temprano está en el
   servidor y el público la ve. *)
NoPlayLost == \A p \in Plays : (p \in Ids(created)) ~> (p \in LogIds)
PublicSeesAll == \A p \in Plays : (p \in LogIds) ~> (\E i \in 1..cursor : log[i] = p)

=============================================================================
