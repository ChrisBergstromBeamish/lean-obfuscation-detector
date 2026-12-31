import Lean
import SemanticAudit

/-!
Check the binding between two independently frozen statements. This checks
the compiled expression, not printed types and not equality of proof terms
by proof irrelevance. Ordinary strict review still runs on each target.
-/
open Lean

namespace SemanticReview

structure Request where
  answer : String
  question : String
  certificate : String
  obligation : String

private def lookup (env : Environment) (name : String) : IO ConstantInfo := do
  let some n := Syntax.decodeNameLit ("`" ++ name) |
    throw <| IO.userError s!"invalid declaration name {name}"
  let some ci := env.find? n | throw <| IO.userError s!"unknown declaration {name}"
  return ci

private def problem (code : String) (message : String) : Json :=
  Json.mkObj [("code", toJson code), ("message", toJson message)]

private def sameExpr (a b : Expr) : Bool :=
  a.consumeMData == b.consumeMData

/-- A deliberately narrow grammar. Require closed named models, a named objective,
    and a final proof using exactly recover applied to the reviewed certificate. -/
def inspect (env : Environment) (r : Request) : IO Json := do
  let q ← lookup env r.question
  let a ← lookup env r.answer
  let b ← lookup env r.obligation
  let c ← lookup env r.certificate
  let some raw := b.value? | throw <| IO.userError "missing bridge definition"
  let some question := q.value? | throw <| IO.userError "missing question definition"
  let some proof := a.value? (allowOpaque := true) | throw <| IO.userError "missing answer proof"
  let prop := raw.consumeMData
  unless prop.isAppOfArity ``SemanticAudit.Certified 5 do
    return problem "SEMANTIC_SHAPE" "The frozen bridge must have the form Certified compact expanded objective."
  let args := prop.getAppArgs
  let left := args[2]!.consumeMData
  let right := args[3]!.consumeMData
  let objective := args[4]!.consumeMData
  let mut required := #[r.question, r.obligation, r.answer, r.certificate,
                         "SemanticAudit.Model", "SemanticAudit.Certified", "SemanticAudit.Same",
                         "SemanticAudit.recover", "SemanticAudit.Same.equal"]
  for term in #[left, right, objective] do
    let .const n [] := term |
      return problem "SEMANTIC_BINDING" "Use named closed definitions for both models and the objective."
    let some (.defnInfo _) := env.find? n |
      return problem "SEMANTIC_BINDING" "A model or the objective is not a transparent definition."
    required := required.push n.toString
  if left == right then
    return problem "SEMANTIC_IDENTITY" "Both model names are identical. Supply the separate expansion."
  let some (.defnInfo goal) := env.find? objective.constName! |
    return problem "SEMANTIC_OBJECTIVE" "Expected a definition of the objective."
  let .lam _ _ body _ := goal.value.consumeMData |
    return problem "SEMANTIC_OBJECTIVE" "Write the objective with an explicit model binder."
  unless body.hasLooseBVar 0 do
    return problem "SEMANTIC_OBJECTIVE" "The objective ignores its model."
  let expected := mkApp objective left
  unless sameExpr question expected && sameExpr a.type expected do
    return problem "SEMANTIC_QUESTION" "Both the compact request and answer must state objective compact."
  unless sameExpr c.type prop do
    return problem "SEMANTIC_CERTIFICATE" "The certificate does not state the exact reviewed bridge."
  let term := proof.consumeMData
  unless term.isAppOfArity ``SemanticAudit.recover 6 do
    return problem "SEMANTIC_RETURN" "The final proof must be a direct application of SemanticAudit.recover."
  let applied := term.getAppArgs
  -- Do not compare proofs using Kernel.isDefEq. Two proofs of the same
  -- proposition are definitionally equal even when they use different lemmas.
  unless applied[5]!.consumeMData.isConstOf c.name &&
         (List.range 5).all (fun i => sameExpr args[i]! applied[i]!) do
    return problem "SEMANTIC_LINK" "The recovery term calls a different certificate or changes its arguments."
  return Json.mkObj [
    ("code", toJson "BOUND"), ("compact", toJson left.constName!.toString),
    ("expanded", toJson right.constName!.toString), ("objective", toJson objective.constName!.toString),
    ("certificate", toJson r.certificate), ("answer", toJson r.answer),
    ("requiredScope", toJson required)]

end SemanticReview
