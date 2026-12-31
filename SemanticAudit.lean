import Init

/-!
# T24 · Observational equivalence

The reviewer chooses the common carriers and what may be hidden. Membership
predicates serve as sets. An accepted input can have an empty fibre. Keep
observable failure states in O whenever the problem distinguishes them.
-/

namespace SemanticAudit

universe u v w

structure Model (I : Type u) (O : Type v) where
  domain : I → Prop
  graph : I → O → Prop
  supported : ∀ i o, graph i o → domain i

variable {I : Type u} {O : Type v} {W : Type w}

/-- Only auxiliary witnesses go here. The same witness must meet its own
    admission and row constraints. Visible data remain in I or O. -/
def project (valid : I → W → Prop) (row : I → W → O → Prop) : Model I O where
  domain i := ∃ w, valid i w
  graph i o := ∃ w, valid i w ∧ row i w o
  supported _ _ proof := by
    obtain ⟨w, hw, _⟩ := proof
    exact ⟨w, hw⟩

/-- Set inclusion in both components. -/
def Refines (a b : Model I O) : Prop :=
  (∀ i, a.domain i → b.domain i) ∧ (∀ i o, a.graph i o → b.graph i o)

/-- Pointwise equality of domains and of observable input/output pairs. -/
structure Same (a b : Model I O) : Prop where
  domains : ∀ i, a.domain i ↔ b.domain i
  rows : ∀ i o, a.graph i o ↔ b.graph i o

variable {a b c : Model I O}

theorem same_iff : Same a b ↔ Refines a b ∧ Refines b a := by
  constructor
  · intro h
    exact ⟨⟨fun i => (h.domains i).mp, fun i o => (h.rows i o).mp⟩,
           ⟨fun i => (h.domains i).mpr, fun i o => (h.rows i o).mpr⟩⟩
  · rintro ⟨⟨fd, fr⟩, ⟨bd, br⟩⟩
    exact ⟨fun i => ⟨fd i, bd i⟩, fun i o => ⟨fr i o, br i o⟩⟩

theorem Same.trans (ab : Same a b) (bc : Same b c) : Same a c :=
  ⟨fun i => (ab.domains i).trans (bc.domains i),
   fun i o => (ab.rows i o).trans (bc.rows i o)⟩

/-- A single concrete input or pair in either symmetric difference suffices. -/
def Difference (a b : Model I O) : Prop :=
  (∃ i, (a.domain i ∧ ¬ b.domain i) ∨ (b.domain i ∧ ¬ a.domain i)) ∨
  (∃ i o, (a.graph i o ∧ ¬ b.graph i o) ∨ (b.graph i o ∧ ¬ a.graph i o))

theorem Difference.refutes (w : Difference a b) : ¬ Same a b := by
  intro h
  rcases w with ⟨i, hi⟩ | ⟨i, o, hio⟩
  · rcases hi with ⟨x, n⟩ | ⟨x, n⟩
    · exact n ((h.domains i).mp x)
    · exact n ((h.domains i).mpr x)
  · rcases hio with ⟨x, n⟩ | ⟨x, n⟩
    · exact n ((h.rows i o).mp x)
    · exact n ((h.rows i o).mpr x)

/-- Extensional equality is sufficient to transport even an objective with
    nested quantifiers. The support field is proof-irrelevant. -/
theorem Same.equal (h : Same a b) : a = b := by
  cases a with
  | mk da ga sa =>
    cases b with
    | mk db gb sb =>
      have hd : da = db := funext fun i => propext (h.domains i)
      have hg : ga = gb := funext fun i => funext fun o => propext (h.rows i o)
      cases hd
      cases hg
      rfl

/-- Operational certificate. The nonempty-domain safeguard is separate
    from Same, which also applies to empty models. The question must be able
    to fail. An objective that ignores its model has one answer for all
    models, so it cannot have both this counterexample and the result. -/
structure Certified (compact expanded : Model I O) (objective : Model I O → Prop) : Prop where
  inhabited : ∃ i, compact.domain i
  refutable : ∃ m : Model I O, ¬ objective m
  same : Same compact expanded
  result : objective expanded

/-- The canonical final proof carries the expanded result back to the
    original question. The auditor inspects this exact application. -/
theorem recover {objective : Model I O → Prop} (h : Certified a b objective) :
    objective a := by
  obtain ⟨_, _, equivalence, expandedProof⟩ := h
  exact equivalence.equal.symm ▸ expandedProof

end SemanticAudit
