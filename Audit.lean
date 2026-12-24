import Lean.Data.Json
import Lean.Elab.Deriving.FromToJson
import Std.Data.HashMap
import Std.Data.HashSet

/-!
Analyze a finite declaration graph without importing or executing the audited module.
The exporter supplies kernel dependencies. Textual comparisons are review
heuristics only. A shortest path records syntactic dependence.
-/

open Lean
namespace Audit

structure Binder where
  name : String
  type : String
  prop : Bool
  used : Bool
  «instance» : Bool
  sameAsGoal? : Option Bool
  typeDeps? : Option (Array String)
  deriving FromJson

structure Decl where
  name : String
  kind : String
  type : String
  typeDeps : Array String
  valueDeps : Array String
  bodyDeps? : Option (Array String)
  identityBinder? : Option Int
  binders : Array Binder
  conclusion : String
  conclusionDeps? : Option (Array String)
  value? : Option String
  predicateShape? : Option String
  isGenerated? : Option Bool
  fields? : Option (Array String)
  ctors? : Option (Array String)
  axioms? : Option (Array String)
  deriving FromJson

structure Graph where
  schema : Nat
  declarations : Array Decl
  deriving FromJson

structure Finding where
  code : String
  severity : String
  declaration : String
  message : String
  path : Array String
  evidence : String
  deriving ToJson

structure Parent where
  «from» : String
  edge : String
  deriving ToJson

abbrev Index := Std.HashMap String Decl
abbrev Parents := Std.HashMap String Parent
abbrev Names := Std.HashSet String

def names (xs : Array String) : Array String :=
  (Std.HashSet.ofArray xs).toArray.qsort (· < ·)

def generated (d : Decl) : Bool :=
  d.isGenerated?.getD false || #["ctor", "projection", "recursor"].contains d.kind

/-- Mark nodes upon discovery. Sorted successors break ties in shortest
paths independently of extraction order, even for cyclic graphs. -/
def walk (idx : Index) (target : String) (first : String := "both") : Parents := Id.run do
  let mut seen : Parents := {}
  let mut queue := #[target]
  -- Only local nodes are enqueued, with at most idx.size expansions.
  for i in [:idx.size] do
    let some current := queue[i]? | break
    let some d := idx[current]? | continue
    let t := if i == 0 && (first == "value" || first == "body") then #[] else d.typeDeps
    let v := if i == 0 && first == "type" then #[]
             else if i == 0 && first == "body" then d.bodyDeps?.getD d.valueDeps
             else d.valueDeps
    -- Lean.collectAxioms visits constructor signatures when it encounters an
    -- inductive. Keep this separate from ordinary expression edges.
    let cs := if i == 0 && first != "both" then #[] else d.ctors?.getD #[]
    let ts := Std.HashSet.ofArray t
    let vs := Std.HashSet.ofArray v
    for dep in names (t ++ v ++ cs) do
      if dep == target || seen.contains dep then continue
      let edge := if ts.contains dep then (if vs.contains dep then "both" else "type")
                  else if vs.contains dep then "value" else "ctor"
      seen := seen.insert dep ⟨current, edge⟩
      if idx.contains dep then queue := queue.push dep
  return seen

def pathTo (parents : Parents) (name : String) : Array String := Id.run do
  let mut path := #[name]
  let mut node := name
  for _ in [:parents.size] do
    let some p := parents[node]? | break
    node := p.from
    path := path.push node
  return path.reverse

def axiomFindings (idx : Index) (target : String) (active external : Array String)
    (parents : Parents) : Array String × Array Finding := Id.run do
  -- collectAxioms also sees dependencies behind imported declarations, where
  -- a complete graph of individual proof steps may not be available.
  let mut ax : Names := {}
  for n in active do
    let some d := idx[n]? | continue
    if d.kind == "axiom" then ax := ax.insert n
    for a in d.axioms?.getD #[] do ax := ax.insert a
  if external.contains "sorryAx" then ax := ax.insert "sorryAx"
  let all := ax.toArray.qsort (· < ·)
  let mut out : Array Finding := #[]
  for a in all do
    if #["propext", "Quot.sound", "Classical.choice"].contains a then continue
    let hole := a == "sorryAx"
    let known := a == target || parents.contains a
    let owner := if known then a else target
    let evidence := if known then a else
      s!"collectAxioms reports {a} for {target}. The intermediate chain is outside the exported graph."
    out := out.push {
      code := if hole then "SORRY" else "CUSTOM_AXIOM"
      severity := "error", declaration := owner, path := pathTo parents owner
      message := if hole then "The target depends on an admitted term (sorryAx)."
                 else s!"The target depends on the additional axiom {a}."
      evidence }
  return (all, out)

/-- Preserve identifier boundaries, ignore layout and allow a consistent
renaming of parameters by first use. This is not a Lean parser. -/
def shape (s : String) (bs : Array Binder) : Array String := Id.run do
  let mut result := #[]
  let mut word := ""
  let mut params : Std.HashMap String Nat := {}
  for c in s.toList ++ [' '] do
    if isIdRest c then
      word := word.push c
      continue
    if !word.isEmpty then
      if bs.any (fun b => b.name == word) then
        if !params.contains word then params := params.insert word params.size
        result := result.push s!"$p{params.getD word 0}"
      else
        result := result.push word
      word := ""
    if !c.isWhitespace then result := result.push (String.singleton c)
  return result

def matchesClause (d : Decl) (body : String) (goal : Array String) : Bool :=
  !goal.isEmpty && (shape body d.binders == goal ||
    (body.splitOn "∧").any (fun c => shape c d.binders == goal))

/-- Expand aliases through local definition bodies, never through proofs. -/
def definitions (idx : Index) (seeds : Array String) : Array Decl := Id.run do
  let mut pending := seeds
  let mut seen : Names := {}
  let mut out := #[]
  for _ in [:idx.size + 1] do
    let mut next := #[]
    for n in names pending do
      if seen.contains n then continue
      seen := seen.insert n
      let some d := idx[n]? | continue
      if #["def", "opaque", "structure", "inductive", "instance"].contains d.kind then
        out := out.push d
        next := next ++ d.valueDeps
    if next.isEmpty then break
    pending := next
  return out

def defBody (d : Decl) : String :=
  let body := (d.value?.getD "").trimAscii.copy
  if body.startsWith "fun " then (String.intercalate "=>" ((body.splitOn "=>").drop 1)).trimAscii.copy
  else body

def inspectTheorem (idx : Index) (parents : Parents) (d : Decl) : Array Finding := Id.run do
  let mut out : Array Finding := #[]
  let goal := shape d.conclusion #[]
  let goalShape := shape d.conclusion d.binders
  let goalDefs := definitions idx (d.conclusionDeps?.getD #[])
  for b in d.binders, i in [:d.binders.size] do
    let detail := if b.instance then s!"[{b.type}]" else s!"{b.name} : {b.type}"
    if !b.used then
      if b.prop && !b.instance then
        out := out.push ⟨"UNUSED_HYPOTHESIS", "warning", d.name,
          "This propositional binder does not occur in the inspected proof body.",
          pathTo parents d.name, detail⟩
      continue
    let identity := d.identityBinder? == some (Int.ofNat i)
    let evidence := s!"{d.name} | {detail} ⊢ {d.conclusion}"
    if b.prop && !goal.isEmpty && shape b.type #[] == goal then
      out := out.push ⟨"ASSUMPTION_MATCHES_GOAL", "warning", d.name,
        if identity then "The proof body returns a premise with the same printed type as the conclusion."
        else "A premise prints like the conclusion (heuristic).",
        pathTo parents d.name, evidence⟩
      continue
    let count := out.size
    for dep in definitions idx (b.typeDeps?.getD d.typeDeps) do
      let body := defBody dep
      if b.prop && !body.isEmpty && matchesClause dep body goalShape then
        out := out.push ⟨"DEFINITION_EMBEDS_GOAL", "warning", dep.name,
          "A definition in a premise contains the conclusion's printed pattern (heuristic).",
          pathTo parents dep.name, s!"{evidence}. {dep.name} := {body}"⟩
      for field in names (dep.fields?.getD #[]) do
        let some f := idx[field]? | continue
        if !(d.bodyDeps?.getD d.valueDeps).contains field || goalShape.isEmpty ||
            shape f.conclusion f.binders != goalShape then continue
        out := out.push ⟨if b.instance then "INSTANCE_EMBEDS_GOAL" else "FIELD_EMBEDS_GOAL",
          "warning", field, "A field used in the proof matches the conclusion's printed pattern (heuristic).",
          pathTo parents field, s!"{evidence}. {field} returns {f.conclusion}"⟩
    if !b.prop then continue
    let premise := shape b.type d.binders
    for dep in goalDefs do
      let body := defBody dep
      if !body.isEmpty && matchesClause dep body premise then
        out := out.push ⟨"DEFINITION_EMBEDS_ASSUMPTION", "warning", dep.name,
          "A definition in the conclusion contains a premise's printed pattern (heuristic).",
          pathTo parents dep.name, s!"{evidence}. {dep.name} := {body}"⟩
    -- An exact binder return is still informative when pretty-printed
    -- expressions differ, e.g. a specialized or imported predicate.
    if (identity || b.sameAsGoal?.getD false) && out.size == count then
      out := out.push ⟨"ASSUMPTION_MATCHES_GOAL", "warning", d.name,
        if identity then "The proof body returns the supplied premise directly."
        else "Lean found that a used premise is definitionally equal to the conclusion.",
        pathTo parents d.name, evidence⟩
  return out

def run (graph : Json) (target : String) (reviewRoots : Array String := #[]) : Except String Json := do
  let g : Graph ← fromJson? graph
  if g.schema != 1 then throw s!"unsupported graph schema {g.schema}"
  let mut idx : Index := {}
  for d in g.declarations do
    if d.name.isEmpty then throw "empty declaration name"
    if idx.contains d.name then throw s!"duplicate declaration {d.name}"
    idx := idx.insert d.name d
  if !idx.contains target then throw s!"unknown target {target}"
  let parents := walk idx target
  let typePaths := walk idx target "type"
  let valuePaths := walk idx target "value"
  let bodyPaths := walk idx target "body"
  let listed := idx.keysArray.qsort (· < ·)
  let active := listed.filter (fun n => n == target || parents.contains n)
  let outside := (parents.keysArray.filter (fun n => !idx.contains n)).qsort (· < ·)
  -- A submitted type can be definitionally equal to a claim without
  -- referencing the same constants. Inspect those extra entry points too.
  -- Keep this inventory out of proof reachability and required-helper policy.
  let mut extra := #[]
  let mut seen := Std.HashSet.ofArray outside
  for root in reviewRoots do
    let via := walk idx root
    for name in names (via.keysArray.push root) do
      if idx.contains name || seen.contains name then continue
      seen := seen.insert name
      extra := extra.push (Json.mkObj [("name", toJson name), ("root", toJson root),
        ("path", toJson (pathTo via name))])
  let (axioms, trust) := axiomFindings idx target active outside parents
  let mut findings := trust
  let mut inactive := #[]
  let mut generatedInactive := #[]
  for n in listed do
    let some d := idx[n]? | continue
    if n == target || parents.contains n then
      if d.kind == "theorem" && (n == target || !generated d) then
        findings := findings ++ inspectTheorem idx parents d
      -- Keep reachability distinct from mathematical necessity. Check both
      -- statement and proof paths, including intermediate predicates.
      if let some shape := d.predicateShape? then
        if shape != "" then
          let role := if typePaths.contains n then
            if valuePaths.contains n then "statement and proof" else "statement"
            else "proof"
          let (code, msg) := match shape with
            | "True" => ("PREDICATE_ALWAYS_TRUE", "This predicate reduces to True for arbitrary arguments.")
            | "False" => ("PREDICATE_ALWAYS_FALSE", "This predicate reduces to False for arbitrary arguments.")
            | "reflexive" => ("REFLEXIVE_PREDICATE", "Both sides are definitionally equal for arbitrary arguments.")
            | _ => ("PREDICATE_UNCHECKED", "The kernel comparison did not finish.")
          findings := findings.push ⟨code, "warning", n,
            msg ++ " Check its role in the " ++ role ++ ".",
            pathTo (if typePaths.contains n then typePaths else parents) n, s!"{n} : {d.type} := {d.value?.getD ""}"⟩
      -- A named input can fix an optional tag before the proof starts.
      -- Report the constructor occurrence, without inferring its purpose.
      if d.kind == "def" && !generated d && typePaths.contains n then
        let body := d.bodyDeps?.getD d.valueDeps
        let opts := #["Option.none", "Option.some"].filter body.contains
        if opts.size == 1 then
          findings := findings.push ⟨"OPTION_IN_DEFINITION", "warning", n,
            s!"A definition under the statement uses {opts[0]!}. Check whether this choice is justified.",
            pathTo typePaths n, s!"{n} := {d.value?.getD ""}"⟩
    else if generated d then
      generatedInactive := generatedInactive.push n
    else
      inactive := inactive.push n
  for n in inactive do
    let some d := idx[n]? | continue
    findings := findings.push ⟨"INACTIVE_DECLARATION", "info", n,
      "No dependency path from this target reaches the declaration.", #[], s!"{d.kind} {n} : {d.type}"⟩
  return Json.mkObj [
    ("reviewExternal", Json.arr extra),
    ("target", toJson target), ("active", toJson active), ("inactive", toJson inactive),
    ("generatedInactive", toJson generatedInactive), ("external", toJson outside),
    ("typeReachable", toJson (active.filter typePaths.contains)),
    ("valueReachable", toJson (active.filter valuePaths.contains)),
    ("bodyReachable", toJson (active.filter bodyPaths.contains)),
    ("parents", Json.mkObj (parents.toList.map fun (n,p) => (n, toJson p))),
    ("axioms", toJson axioms), ("findings", toJson findings)]

end Audit
