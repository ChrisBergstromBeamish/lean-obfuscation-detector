import Lean
import SemanticAudit
import Fingerprint

/-!
Check the binding between two independently frozen statements. This checks
the compiled expression, not printed types and not equality of proof terms
by proof irrelevance. Ordinary strict review still runs on each target.
-/
open Lean Meta

namespace SemanticReview

structure Request where
  answer : String
  question : String
  certificate : String
  obligation : String

open Fingerprint (nameText)

/-- One fingerprint for the whole module SemanticAudit, which a project may
    carry as its own copy. Every declaration counts, except the proofs of
    theorems. The strict reports check the axioms behind those. -/
private def library (env : Environment) : BaseIO String := do
  let some i := env.getModuleIdx? `SemanticAudit | return "missing"
  let cache ← IO.mkRef {}
  let mut all := ""
  for ci in env.header.moduleData[i]!.constants.qsort (fun a b => Name.lt a.name b.name) do
    let kind := match ci with
      | .inductInfo d => s!"inductive {d.numParams} {d.ctors.map nameText}"
      | .ctorInfo _ => "constructor"
      | .thmInfo _ => "theorem"
      | .defnInfo _ => "definition"
      | _ => "other"
    let value ← match ci, ci.value? (allowOpaque := true) with
      | .thmInfo _, _ | _, none => pure ""
      | _, some v => Fingerprint.expr cache v ci.levelParams
    all := all ++ s!"{nameText ci.name} {kind} {← Fingerprint.expr cache ci.type ci.levelParams} {value}\n"
  return Fingerprint.hex (Fingerprint.sha256 all.toUTF8)

open Elab Term in
/-- The same fingerprint for the file that this program was built with. -/
elab "own_library%" : term => do return toExpr (← library (← getEnv))

private def ownLibrary : String := own_library%

private def lookup (env : Environment) (name : String) : MetaM ConstantInfo := do
  let some n := Syntax.decodeNameLit ("`" ++ name) |
    throwError "invalid declaration name {name}"
  let some ci := env.find? n | throwError "unknown declaration {name}"
  return ci

private def problem (code : String) (message : String) : Json :=
  Json.mkObj [("code", toJson code), ("message", toJson message)]

private def sameExpr (a b : Expr) : Bool :=
  a.consumeMData == b.consumeMData

/-- Unfold both models and compare them. A second name, a copy of the body or
    a rebuilt structure is the same model. Stop after a fixed effort. -/
private def compareModels (a b : Expr) : MetaM String :=
  tryCatchRuntimeEx
    (withCurrHeartbeats <| withTheReader Core.Context ({ · with maxHeartbeats := 200000000 }) <|
      withTransparency .all do return if ← isDefEq a b then "same" else "not equal by definition")
    fun _ => return "undecided"

/-- A deliberately narrow grammar. Require closed named models, a named objective,
    and a final proof using exactly recover applied to the reviewed certificate. -/
def inspect (r : Request) : MetaM Json := do
  let env ← getEnv
  let q ← lookup env r.question
  let a ← lookup env r.answer
  let b ← lookup env r.obligation
  let c ← lookup env r.certificate
  let some raw := b.value? | throwError "missing bridge definition"
  let some question := q.value? | throwError "missing question definition"
  let some proof := a.value? (allowOpaque := true) | throwError "missing answer proof"
  let prop := raw.consumeMData
  unless prop.isAppOfArity ``SemanticAudit.Certified 5 do
    return problem "SEMANTIC_SHAPE" "The frozen bridge must have the form Certified compact expanded objective."
  unless (← library env) == ownLibrary do
    return problem "SEMANTIC_LIBRARY"
      "This project has another version of SemanticAudit.lean. Copy in the file of this release and freeze again."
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
    required := required.push (nameText n)
  if left == right then
    return problem "SEMANTIC_IDENTITY" "Both model names are identical. Supply the separate expansion."
  let expansion ← compareModels left right
  if expansion == "same" then
    return problem "SEMANTIC_IDENTITY"
      "Lean finds the two models equal by definition. Use check."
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
    ("code", toJson "BOUND"), ("compact", toJson (nameText left.constName!)),
    ("expanded", toJson (nameText right.constName!)), ("expansion", toJson expansion),
    ("objective", toJson (nameText objective.constName!)),
    ("certificate", toJson r.certificate), ("answer", toJson r.answer),
    ("requiredScope", toJson required)]

end SemanticReview
