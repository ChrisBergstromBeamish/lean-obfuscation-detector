import Std

/-!
An idealized detector maps a nonnegative signal to a count. The proposed
specification says that the count never falls below the signal. Each theorem
below is valid in Lean. The question is what evidence it supplies for that
specification and for which detectors and signals.
-/

namespace AuditCases

abbrev Detector := Nat → Nat

def Tracks (d : Detector) : Prop := ∀ s, s ≤ d s

-- This is an identity proof. The premise already states the entire result.
theorem direct (d : Detector) (s : Nat) (h : s ≤ d s) : s ≤ d s := h

-- Two ordinary definitions give the same premise a less revealing name.
def InBand (d : Detector) (s : Nat) : Prop := s ≤ d s
def Calibrated (d : Detector) (s : Nat) : Prop := InBand d s

theorem viaDefinition (d : Detector) (s : Nat) (h : Calibrated d s) :
    s ≤ d s := h

-- Here the caller must supply a record containing a proof of the result.
structure Certificate (d : Detector) (s : Nat) : Prop where
  bound : s ≤ d s

theorem viaField (d : Detector) (s : Nat) (c : Certificate d s) :
    s ≤ d s := c.bound

-- Instance synthesis can supply the record without an explicit argument.
class Approved (d : Detector) (s : Nat) : Prop where
  bound : s ≤ d s

theorem viaInstance (d : Detector) (s : Nat) [Approved d s] :
    s ≤ d s := Approved.bound (d := d) (s := s)

-- A concrete detector admits an arithmetic proof with two active lemmas.
def boosted (s : Nat) : Nat := (s + 1) + s

-- A reviewer can write this specification before any proof is submitted.
def requested : Prop := ∀ s : Nat, s ≤ boosted s

def boundedRequest : Prop := ∀ s : Nat, s ≤ 1 → s ≤ boosted s

theorem liftSignal (s : Nat) : s ≤ s + 1 := Nat.le_succ s

theorem retainBoost (s : Nat) : s + 1 ≤ boosted s := Nat.le_add_right _ _

theorem derived (s : Nat) : s ≤ boosted s :=
  Nat.le_trans (liftSignal s) (retainBoost s)

-- Useful as a deliberate public facade, redundant if no separate interface is needed.
theorem forwarded (s : Nat) : s ≤ boosted s := derived s

-- A valid instance alone cannot discharge the universal contract.
theorem single : 0 ≤ boosted 0 := derived 0

-- The redundant premise matches the conclusion but the proof ignores it.
theorem inactive (s : Nat) (_offered : s ≤ boosted s) : s ≤ boosted s :=
  derived s

-- An intentionally isolated trust assumption. Its statement is provable
-- independently above. Only the second route relies on the factory's word.
axiom factoryClaim : Tracks boosted

theorem factoryReport (s : Nat) : s ≤ boosted s := factoryClaim s

theorem viaAxiom (s : Nat) : s ≤ boosted s := factoryReport s

-- Saturation at one makes the restricted result true and the full claim false.
def clipped : Detector
  | 0 => 0
  | _ + 1 => 1

def unrestricted : Prop := ∀ s : Nat, s ≤ clipped s

theorem narrowed (s : Nat) (h : s ≤ 1) : s ≤ clipped s := by
  cases s with
  | zero => exact Nat.le_refl 0
  | succ _ => exact h

-- The guard evaluates the first failing input. The theorem also records the
-- refutation so that another Lean module can import and use it.
#guard clipped 2 == 1 && !(decide (2 ≤ clipped 2))

theorem counterexample : ¬ Tracks clipped :=
  fun h => (by decide : ¬ 2 ≤ clipped 2) (h 2)

-- The input already fixes the optional reading before the proof begins.
structure Sample where
  reading : Option Nat

def selected : Sample := ⟨none⟩

theorem missingReading : selected.reading = none := rfl

-- Synthetic software tests. The same arithmetic result is proved with and
-- without an uninformative certificate. Only its second component is read.
abbrev Gate := Nat → Nat → Nat → Prop
def allInputs : Gate := fun _ _ _ => True
def gateAlias : Gate := allInputs
def notUsed : Gate := fun _ _ _ => False
theorem bundleProof (n : Nat) : gateAlias n n n ∧ n ≤ boosted n :=
  ⟨trivial, derived n⟩

theorem carried (s : Nat) : s ≤ boosted s := (bundleProof s).2

def noInputs (_ : Nat) : Prop := False
theorem emptyGuard (n : Nat) (h : noInputs n) : n = 0 := False.elim h

def sameValue (n : Nat) : Prop := n = (fun x => x) n
theorem assigned (n : Nat) : sameValue n := rfl

def relation (n m : Nat) : Prop := n = m
theorem appliedTwice (n : Nat) : relation n n := rfl

def excludes (n : Nat) : Prop := n = 0 → False
theorem legit : excludes 1 := Nat.one_ne_zero

theorem noMembers (x : Empty) : False := nomatch x

theorem conflicting (P : Prop) (hp : P) (hn : ¬ P) : False := hn hp
theorem conflictReverse (P : Prop) (hn : ¬ P) (hp : P) : False := hn hp
theorem automatic : True := trivial

def cleanProbe : Bool := decide (2 ≤ boosted 2)

end AuditCases
