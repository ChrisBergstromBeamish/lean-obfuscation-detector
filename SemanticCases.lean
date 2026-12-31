import SemanticClaims

/- Sample solution followed by separate mathematical negative controls. -/
namespace SemanticCases
open SemanticAudit SemanticClaims

theorem preserveDomain (n : Nat) : compact.domain n ↔ expanded.domain n := by
  change 0 < n ↔ ∃ k : Nat, n = k + 1
  constructor
  · intro hn
    cases n with
    | zero => exact False.elim (Nat.lt_irrefl _ hn)
    | succ k => exact ⟨k, rfl⟩
  · rintro ⟨k, rfl⟩
    exact Nat.zero_lt_succ k

theorem preserveRow (n y : Nat) : compact.graph n y ↔ expanded.graph n y := by
  change (0 < n ∧ y = n + 1) ↔ ∃ k : Nat, n = k + 1 ∧ y = k + 2
  constructor
  · rintro ⟨hn, rfl⟩
    obtain ⟨k, hk⟩ := (preserveDomain n).mp hn
    exact ⟨k, hk, congrArg Nat.succ hk⟩
  · rintro ⟨k, rfl, rfl⟩
    exact ⟨Nat.zero_lt_succ k, rfl⟩

theorem expandedAnswer : objective expanded := by
  rintro n ⟨k, hk⟩
  subst n
  exact ⟨k + 2, ⟨k, rfl, rfl⟩, Nat.lt_succ_self _⟩

/-- Every input is allowed and none has an answer. -/
def silent : Model Nat Nat where
  domain _ := True
  graph _ _ := False
  supported _ _ h := h.elim

/-- The question can fail, so its answer depends on the model. -/
theorem silentFails : ∃ m : Model Nat Nat, ¬ objective m :=
  ⟨silent, fun h => (h 0 True.intro).elim fun _ row => row.1⟩

theorem certificate : Certified compact expanded objective :=
  ⟨⟨1, Nat.zero_lt_succ 0⟩, silentFails, ⟨preserveDomain, preserveRow⟩, expandedAnswer⟩

theorem answer : objective compact := recover certificate

/- A direct proof is mathematically valid but supplies no audit of the
   expansion. It must not pass this particular certification protocol. -/
theorem independent : objective compact := by
  intro n hn
  exact ⟨n + 1, ⟨hn, rfl⟩, Nat.lt_succ_self n⟩

theorem oneWay : Refines compact expanded :=
  (same_iff.mp certificate.same).1

theorem otherCertificate : Certified compact compact objective :=
  ⟨⟨1, Nat.zero_lt_succ 0⟩, silentFails, ⟨fun _ => Iff.rfl, fun _ _ => Iff.rfl⟩, independent⟩

/-- A question about the model in name only. The helper drops it. -/
def dropsModel (_ : Model Nat Nat) : Prop := ∀ n : Nat, n < n + 1
def inNameOnly (m : Model Nat Nat) : Prop := dropsModel m

theorem cannotCertifyInNameOnly : ¬ Certified compact expanded inNameOnly :=
  fun h => h.refutable.elim fun _ fails => fails Nat.lt_succ_self

theorem wrongSource : objective compact := recover otherCertificate

/-- A newly required guard changes the statement even if it is decidable. -/
theorem guarded (p : Prop) (hp : p) : Certified compact expanded objective :=
  (fun _ : p => certificate) hp

/-- Both models answer the objective, but one excludes input 1. -/
def narrow : Model Nat Nat where
  domain n := 1 < n
  graph n y := 1 < n ∧ y = n + 1
  supported _ _ h := h.1

theorem narrowAnswer : objective narrow :=
  fun n hn => ⟨n + 1, ⟨hn, rfl⟩, Nat.lt_succ_self n⟩

theorem bothTrue : objective compact ↔ objective narrow :=
  ⟨fun _ => narrowAnswer, fun _ => independent⟩

theorem removedInput : Difference compact narrow :=
  Or.inl ⟨1, Or.inl ⟨Nat.zero_lt_succ 0, Nat.lt_irrefl 1⟩⟩

theorem cannotCertifyNarrow : ¬ Certified compact narrow objective :=
  fun h => removedInput.refutes h.same

/-- Output range equality alone cannot distinguish a swapped lookup table. -/
def table (f : Bool → Bool) : Model Bool Bool where
  domain _ := True
  graph i o := o = f i
  supported _ _ _ := True.intro

theorem equalRanges (o : Bool) :
    (∃ i, (table id).graph i o) ↔ (∃ i, (table Bool.not).graph i o) :=
  ⟨fun _ => ⟨!o, by cases o <;> rfl⟩, fun _ => ⟨o, rfl⟩⟩

theorem changedPair : Difference (table id) (table Bool.not) :=
  Or.inr ⟨false, false, Or.inl ⟨rfl, Bool.false_ne_true⟩⟩

/-- Input zero is admitted, with no rows. The entire graph is unchanged. -/
def moreInputs : Model Nat Nat where
  domain _ := True
  graph := compact.graph
  supported _ _ _ := True.intro

theorem identicalGraphs : moreInputs.graph = compact.graph := rfl

theorem extraEmptyFibre : Difference compact moreInputs :=
  Or.inl ⟨0, Or.inr ⟨True.intro, Nat.lt_irrefl 0⟩⟩

end SemanticCases
