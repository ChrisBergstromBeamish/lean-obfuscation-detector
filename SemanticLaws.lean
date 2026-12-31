import SemanticAudit

/-!
Additional laws, separate from the operational certificate. The converse
using absence of a witness uses classical reasoning. The transport proof
in SemanticAudit.recover does not depend on that converse.
-/
namespace SemanticAudit
universe u v
variable {I : Type u} {O : Type v} {a b : Model I O}

private theorem agree {p q : Prop} (h : ¬ ((p ∧ ¬ q) ∨ (q ∧ ¬ p))) : p ↔ q :=
  ⟨fun hp => Classical.byContradiction fun hn => h (.inl ⟨hp, hn⟩),
   fun hq => Classical.byContradiction fun hn => h (.inr ⟨hq, hn⟩)⟩

/-- Both symmetric differences are empty, including the input set.
    A search that did not find a witness is not a proof of this negation. -/
theorem same_iff_no_difference : Same a b ↔ ¬ Difference a b := by
  constructor
  · exact fun h w => w.refutes h
  · intro absent
    exact ⟨fun i => agree fun w => absent (.inl ⟨i, w⟩),
           fun i o => agree fun w => absent (.inr ⟨i, o, w⟩)⟩

/-- A partial deterministic function with an explicit domain. -/
def deterministic (d : I → Prop) (f : I → O) : Model I O where
  domain := d
  graph i o := d i ∧ o = f i
  supported _ _ h := h.1

/-- Values outside the admitted domain carry no obligation in this encoding.
    Encode specified error outcomes explicitly if they are observable. -/
theorem deterministic_iff (d e : I → Prop) (f g : I → O) :
    Same (deterministic d f) (deterministic e g) ↔
      (∀ i, d i ↔ e i) ∧ (∀ i, d i → f i = g i) := by
  constructor
  · intro h
    exact ⟨h.domains, fun i hi => ((h.rows i (f i)).mp ⟨hi, rfl⟩).2⟩
  · rintro ⟨domains, values⟩
    refine ⟨domains, fun i o => ?_⟩
    constructor
    · rintro ⟨hi, eq⟩
      exact ⟨(domains i).mp hi, eq.trans (values i hi)⟩
    · rintro ⟨hi, eq⟩
      have hd := (domains i).mpr hi
      exact ⟨hd, eq.trans (values i hd).symm⟩

/-- No certificate exists for a question with the same answer for every
    model, however its definition is written. -/
theorem constant_rejected {p : Model I O → Prop} (constant : ∀ x y, p x → p y) :
    ¬ Certified a b p := by
  intro h
  obtain ⟨m, fails⟩ := h.refutable
  exact fails (constant b m h.result)

theorem empty_rejected (empty : ∀ i, ¬ a.domain i) (p : Model I O → Prop) :
    ¬ Certified a b p := by
  intro h
  obtain ⟨i, hi⟩ := h.inhabited
  exact empty i hi

end SemanticAudit
