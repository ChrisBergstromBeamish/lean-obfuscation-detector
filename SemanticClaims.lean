import SemanticAudit

/- Reviewer module. Freeze these two definitions of type Prop before
   evaluating a submission. No proof from SemanticCases is imported. -/
namespace SemanticClaims
open SemanticAudit

/-- A one-based table: a row at input n contains the value n+1. -/
def compact : Model Nat Nat where
  domain n := 0 < n
  graph n y := 0 < n ∧ y = n + 1
  supported _ _ h := h.1

/-- The implementation stores zero-based indices. Only the storage index
    may be hidden. The public input n and output y remain observable. -/
def expanded : Model Nat Nat :=
  project (fun n k : Nat => n = k + 1) (fun _ k y => y = k + 2)

def objective (m : Model Nat Nat) : Prop :=
  ∀ n, m.domain n → ∃ y, m.graph n y ∧ n < y

def question : Prop := objective compact
def obligation : Prop := Certified compact expanded objective

end SemanticClaims
