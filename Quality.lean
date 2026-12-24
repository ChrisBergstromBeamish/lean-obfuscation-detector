import Contract

/- Optional review of a compiled chain against an independently chosen boundary.
   Counts can point to a changed question. They cannot establish logical implication. -/
open Lean Contract
namespace Quality

structure Plan where
  schema : Nat
  target : String
  inspect : Array String
  allowedHelpers : Array String
  facades : Array String
  allowedDefinitions : Array String
  deriving FromJson, ToJson

def parse (j : Json) (target : String) : Except String Plan := do
  let version ← j.getObjValAs? Nat "schema"
  if version == 1 && (← j.getObj?).contains "allowedDefinitions" then
    throw "use schema 2 to review definitions"
  let input := if version == 1 then Json.mergeObj j (Json.mkObj [("allowedDefinitions", Json.arr #[])]) else j
  let p : Plan ← fromJson? input
  if (p.schema != 1 && p.schema != 2) || p.target != target then throw "quality policy version or target mismatch"
  let keys ← (toJson p).getObj?
  for (k, _) in ← j.getObj? do
    if !keys.contains k then throw s!"unknown quality policy field {k}"
  for xs in #[p.inspect, p.allowedHelpers, p.facades, p.allowedDefinitions] do
    if xs.any String.isEmpty || (sorted xs).size != xs.size then throw "invalid or duplicate policy name"
  if p.allowedHelpers.contains target then throw "a target cannot be its own helper"
  if version == 2 then
    if p.allowedDefinitions.any (fun n => n == target || p.allowedHelpers.contains n) then
      throw "separate the target, helpers and definitions"
    if p.facades.any (fun n => n != target && !p.allowedHelpers.contains n) then
      throw "a facade must be the target or a planned helper"
  return p

private def flag (raw : Json) (name code message evidence : String) : Json :=
  Json.mergeObj (issue (str raw "target") code message evidence (tracePath raw name))
    (Json.mkObj [("severity", toJson "warning")])

private def yes (j : Json) (field : String) : Bool :=
  (j.getObjValAs? Bool field).toOption.getD false

private def inputs (bs : Array Json) : Array Json :=
  bs.filter fun b => !yes b "prop" && !yes b "instance"

private def guards (bs : Array Json) : Array Json :=
  bs.filter fun b => yes b "prop" || yes b "instance"

private def showBinders (bs : Array Json) : String :=
  String.intercalate ", " (bs.toList.map fun b => str b "name" ++ " : " ++ str b "type")

/-- Use the kernel comparison for a mismatch. A binder difference only explains
    where to look. In particular, a fixed numeral alone never triggers a warning. -/
def review (p : Plan) (idx : Index) (raw graph : Json) (expected : Option String)
    (frozen matched : Bool) : Except String (Array Json × Json) := do
  let some root := idx[p.target]? | throw "target missing from graph"
  let mut fs := #[]
  let mut generality := "UNCHECKED"
  let mut broader := false
  if let some exp := expected then
    let some goal := idx[exp]? | throw "include the reviewed statement's module in inspect"
    let old := rows goal "expectedBinders"
    let cur := rows root "binders"
    if yes graph "typeMatches" then
      generality := "MATCHED"
    else
      generality := "CHANGED"
      if p.schema == 2 then
        let mut available := (guards old).toList.map fun a => str a "type"
        for b in guards cur do
          let ty := str b "type"
          if available.contains ty then
            available := available.erase ty
          else
            fs := fs.push (flag raw p.target "NEW_PREMISE_CANDIDATE"
              "A guard differs from the reviewed statement. Trace it to the permitted inputs."
              (showBinders #[b]))
        fs := fs.push (flag raw p.target "OPEN_OBLIGATION"
          "The original goal still needs a checked proof or a separately proved conversion."
          (str goal "expectedType"))
      if (inputs cur).size < (inputs old).size || (guards cur).size > (guards old).size then
        fs := fs.push (flag raw p.target "POSSIBLE_SPECIALIZATION"
          "Check for a fixed input or extra premise. Find a case the original claim allowed."
          s!"reviewed [{showBinders old}] | submitted [{showBinders cur}]")
      if (guards cur).size < (guards old).size || (inputs cur).size > (inputs old).size then
        broader := true
        fs := fs.push (flag raw p.target "POSSIBLE_EXPANSION"
          "Check for a removed condition or a new variable. Keep a stronger result separate and prove the original claim."
          s!"reviewed [{showBinders old}] | submitted [{showBinders cur}]")
  if frozen && !matched then generality := "CHANGED"
  if frozen && matched && expected.isNone then generality := "MATCHED"
  if generality == "UNCHECKED" then
    fs := fs.push (flag raw p.target "CLAIM_UNCHECKED"
      "Supply an independent --expect or frozen --contract before accepting the result." (str root "type"))
  -- Equal printed statements and a matching expression hash give candidates
  -- for review, not evidence that one proof can replace another.
  let mut byStatement : Std.HashMap (String × String) (Array String) := {}
  let mut helpers := #[]
  let mut extra := #[]
  let mut wrappers := #[]
  let mut definitions : Array String := #[]
  let mut unplannedDefs : Array String := #[]
  let mut premises : Array Json := #[]
  let mut unusedPlan : Array String := #[]
  for name in strings raw "active" do
    let some d := idx[name]? | continue
    if yes d "isGenerated" || yes d "isEquation" then continue
    let kind := str d "kind"
    if #["def","opaque","instance","structure","inductive"].contains kind then
      definitions := definitions.push name
      if p.schema == 2 && !p.allowedDefinitions.contains name then
        unplannedDefs := unplannedDefs.push name
        fs := fs.push (flag raw name "UNPLANNED_DEFINITION"
          "An active definition or instance is outside the plan. Check what it introduces."
          s!"{kind} {name} | {str d "type"}")
    if kind == "theorem" || kind == "def" || kind == "instance" then
      for b in guards (rows d "binders") do
        premises := premises.push (Json.mkObj [("owner", toJson name), ("binder", b)])
    if kind != "theorem" then continue
    let key := (str d "typeHash", str d "type")
    byStatement := byStatement.insert key ((byStatement.getD key #[]).push name)
    if name != p.target then
      helpers := helpers.push name
      if !p.allowedHelpers.contains name then
        extra := extra.push name
        fs := fs.push (flag raw name "UNPLANNED_HELPER"
          "An active theorem is outside the reviewed plan. Justify the dependency or remove it."
          (str d "type"))
    if p.facades.contains name then continue
    for used in strings d "bodyDeps" do
      let some child := idx[used]? | continue
      if str child "kind" != "theorem" || yes child "isGenerated" || yes child "isEquation" then continue
      if str child "typeHash" == str d "typeHash" && str child "type" == str d "type" then
        wrappers := wrappers.push name
        fs := fs.push (flag raw name "SAME_STATEMENT_FORWARDING"
          "A called theorem has the same statement. Can callers use it directly? Keep intentional public interfaces."
          s!"{name} calls {used} | {str d "type"}")
        break
  if p.schema == 2 then
    for n in p.allowedHelpers ++ p.allowedDefinitions do
      if !(helpers.contains n || definitions.contains n) then
        unusedPlan := unusedPlan.push n
        fs := fs.push (flag raw p.target "UNUSED_PLAN_ENTRY"
          "The planned dependency does not participate in the proof. Check if it can be removed." n)
  let unused := (rows raw "findings").filter (str · "code" == "UNUSED_HYPOTHESIS")
  let duplicates := (byStatement.toList.filterMap fun (_, group) =>
    if group.size > 1 then some (sorted group) else none).toArray
  return (fs, Json.mkObj [
    ("repeatedStatements", toJson (duplicates.qsort (fun a b => a[0]! < b[0]!))),
    ("definitions", toJson (sorted definitions)), ("unplannedDefinitions", toJson (sorted unplannedDefs)),
    ("premises", Json.arr premises), ("unusedPlan", toJson (sorted unusedPlan)),
    ("generality", toJson generality), ("helpers", toJson (sorted helpers)),
    ("unplanned", toJson (sorted extra)), ("forwarders", toJson (sorted wrappers)),
    ("unusedHypotheses", toJson (unused.map (str · "declaration"))),
    ("scope", toJson (if extra.isEmpty && unplannedDefs.isEmpty && !broader then "NO_FLAGS" else "REVIEW")),
    ("elegance", toJson (if wrappers.isEmpty && unused.isEmpty && unusedPlan.isEmpty then "NO_FLAGS" else "REVIEW"))])

end Quality
