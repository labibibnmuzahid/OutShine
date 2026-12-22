---------------------------- MODULE Registration ----------------------------
(***************************************************************************)
(* The OutShine registration protocol between one honest creator, an       *)
(* adversary who corrupts some verifiers, and the registry contract.       *)
(*                                                                         *)
(* Works are pairwise conflicting (each substantially reproduces the       *)
(* others), which is the worst case.  Honest is the honest creator's work. *)
(* Works in Derived can be created by the adversary only after it has seen *)
(* the honest work; works in Free are the adversary's own and are used to  *)
(* attack the registry's consistency with two colluding creators.          *)
(* Cryptography is idealised: commitments hide their content and bind the  *)
(* creator, and signatures cannot be forged.                               *)
(***************************************************************************)
EXTENDS Integers, FiniteSets, TLC

CONSTANTS
    HonestV,        \* honest verifiers
    CorruptV,       \* corrupt verifiers: sign anything, leak what they receive
    Honest,         \* the honest creator's work
    Derived,        \* adversarial works derived from the honest one
    Free,           \* adversarial works created independently of it
    T,              \* signature threshold of the contract
    Delta,          \* contest window in blocks (a parameter of the protocol)
    Net,            \* blocks within which the creator's messages reach every honest
                    \* verifier (a property of the network; Net >= MaxBlock: no bound)
    MaxBlock,       \* model horizon
    PendingCheck    \* honest verifiers compare a work with pending submissions

ASSUME T \in Nat /\ Delta \in Nat /\ Net \in Nat /\ MaxBlock \in Nat

Verifiers == HonestV \cup CorruptV
Works     == {Honest} \cup Derived \cup Free
Conflict(u, w) == u # w

VARIABLES
    block,          \* height of the ledger
    commit,         \* commit[w]: block of w's commitment, 0 if none
    known,          \* known[v]: submissions received by verifier v
    signed,         \* signed[v]: works attested by verifier v
    leaked,         \* the adversary has seen the honest work
    registered      \* works registered as original by the contract

vars == <<block, commit, known, signed, leaked, registered>>

Init == /\ block = 1
        /\ commit = [w \in Works |-> 0]
        /\ known  = [v \in Verifiers |-> {}]
        /\ signed = [v \in Verifiers |-> {}]
        /\ leaked = FALSE
        /\ registered = {}

(* ------------------------------------------------------------- creators *)
Commit(w) == /\ commit[w] = 0
             /\ (w \in Derived) => leaked
             /\ commit' = [commit EXCEPT ![w] = block]
             /\ UNCHANGED <<block, known, signed, leaked, registered>>

(* A work is disclosed only after its commitment is on the ledger.  The     *)
(* adversary delivers its own works to any verifier at any time.            *)
Deliver(w, v) == /\ commit[w] # 0
                 /\ (w = Honest) => block > commit[w]
                 /\ w \notin known[v]
                 /\ known'  = [known EXCEPT ![v] = @ \cup {w}]
                 /\ leaked' = (leaked \/ (w = Honest /\ v \in CorruptV))
                 /\ UNCHANGED <<block, commit, signed, registered>>

(* ------------------------------------------------------------ verifiers *)
CanSign(v, w) ==
    /\ w \in known[v]
    /\ block >= commit[w] + Delta
    /\ \A r \in registered \cap known[v] : ~Conflict(r, w)
    /\ PendingCheck => /\ \A u \in signed[v] : ~Conflict(u, w)
                       /\ \A u \in known[v] : Conflict(u, w) => commit[w] < commit[u]

SignHonest(v, w) == /\ v \in HonestV /\ w \notin signed[v] /\ CanSign(v, w)
                    /\ signed' = [signed EXCEPT ![v] = @ \cup {w}]
                    /\ UNCHANGED <<block, commit, known, leaked, registered>>

SignCorrupt(v, w) == /\ v \in CorruptV /\ w \notin signed[v] /\ commit[w] # 0
                     /\ signed' = [signed EXCEPT ![v] = @ \cup {w}]
                     /\ UNCHANGED <<block, commit, known, leaked, registered>>

(* ------------------------------------------------------------- contract *)
Reveal(w) == /\ w \notin registered
             /\ commit[w] # 0
             /\ block > commit[w] + Delta             \* contest window, enforced on chain
             /\ Cardinality({v \in Verifiers : w \in signed[v]}) >= T
             /\ registered' = registered \cup {w}
             /\ leaked' = (leaked \/ w = Honest)
             /\ UNCHANGED <<block, commit, known, signed>>

Tick == /\ block < MaxBlock
        /\ (commit[Honest] # 0 /\ block + 1 > commit[Honest] + Net)
              => \A v \in HonestV : Honest \in known[v]
        /\ block' = block + 1
        /\ UNCHANGED <<commit, known, signed, leaked, registered>>

Next == \/ Tick
        \/ \E w \in Works : Commit(w) \/ Reveal(w)
        \/ \E w \in Works, v \in Verifiers : Deliver(w, v) \/ SignHonest(v, w) \/ SignCorrupt(v, w)

Fairness == /\ WF_vars(Tick)
            /\ WF_vars(Commit(Honest)) /\ WF_vars(Reveal(Honest))
            /\ \A v \in HonestV : WF_vars(Deliver(Honest, v)) /\ WF_vars(SignHonest(v, Honest))

Spec     == Init /\ [][Next]_vars
FairSpec == Spec /\ Fairness

(* ----------------------------------------------------------- properties *)
TypeOK == /\ block \in 1..MaxBlock
          /\ commit \in [Works -> 0..MaxBlock]
          /\ known \in [Verifiers -> SUBSET Works] /\ signed \in [Verifiers -> SUBSET Works]
          /\ leaked \in BOOLEAN /\ registered \in SUBSET Works

(* No two conflicting works are ever registered as original. *)
ConflictExclusion == \A u, w \in registered : ~Conflict(u, w)

(* A work derived from the honest creator's disclosure is never registered. *)
Priority == registered \cap Derived = {}

(* The honest creator, who commits before the horizon closes, is registered. *)
HonestRegisters == (commit[Honest] # 0 /\ commit[Honest] + Delta + 1 <= MaxBlock) ~> (Honest \in registered)

Symmetry == Permutations(HonestV) \cup Permutations(CorruptV)
=============================================================================
