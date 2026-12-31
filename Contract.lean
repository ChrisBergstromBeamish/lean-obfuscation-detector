import Lean.Data.Json
import Lean.Elab.Deriving.FromToJson
import Std.Data.HashMap
import Std.Data.HashSet

/-!
A reviewer freezes a statement separately from the candidate proof. Follow
the statement through local definitions and constructor signatures. A proof
of a helper theorem may change without changing its statement.
-/
open Lean
namespace Contract

def str (j : Json) (k : String) : String :=
  ((j.getObjValD k).getStr?).toOption.getD ""

def strings (j : Json) (k : String) : Array String :=
  (j.getObjValAs? (Array String) k).toOption.getD #[]

def rows (j : Json) (k : String) : Array Json :=
  ((j.getObjValD k).getArr?).toOption.getD #[]

abbrev Index := Std.HashMap String Json

def index (graph : Json) : Index := Id.run do
  let mut m : Index := {}
  for d in rows graph "declarations" do
    m := m.insert (str d "name") d
  return m

structure Lock where
  name : String
  module : String
  kind : String
  type : String
  typeHash : String
  valueHash : String
  preview : String
  references : Array String
  deriving BEq, FromJson, ToJson

/-- Freeze a reviewer's closed Boolean test independently of the submission. -/
structure Probe where
  name : String
  module : String
  expression : String
  expressionHash : String
  result : Bool
  deriving FromJson, ToJson

structure Spec where
  schema : Nat
  question : String
  source : String
  target : String
  statement : String
  statementHash : String
  definitions : Array Lock
  boundary : Array String
  required : Array String
  forbidden : Array String
  probes : Array Probe := #[]
  deriving FromJson, ToJson

def sorted (xs : Array String) :=
  (Std.HashSet.ofArray xs).toArray.qsort (· < ·)

/-- Schema 3 locks SHA-256 digests. Schemas 1 and 2 hold Lean's 32-bit
    expression hashes, which do not resist a deliberate collision. -/
def strong (schema : Nat) : Bool := schema >= 3

private def print (d : Json) (part : String) (strong : Bool) : String :=
  str d (part ++ if strong then "Digest" else "Hash")

private def lockDecl (d : Json) (strong : Bool) : Lock :=
  -- Lean accepts any proof of a statement in place of another.
  let proof := str d "kind" == "theorem" ||
    (strong && (d.getObjValAs? Bool "isProof").toOption.getD false)
  { name := str d "name", module := str d "module", kind := str d "kind"
    type := str d "type", typeHash := print d "type" strong
    valueHash := if proof then "" else print d "value" strong
    preview := str d "value"
    references := sorted (strings d "typeDeps" ++ strings d "fields" ++
      strings d "ctors" ++ (if proof then #[] else strings d "valueDeps")) }

def freeze (idx : Index) (source target question : String) (strong : Bool := true) :
    Except String Spec := do
  let some root := idx[source]? | throw s!"declaration {source} not found in scope"
  let isSpec := str root "expectedType" != ""
  if !isSpec && str root "kind" != "theorem" then
    throw "expected a theorem or a closed definition of type Prop"
  let mut queue := strings root (if isSpec then "valueDeps" else "typeDeps")
  let mut seen := Std.HashSet.ofArray queue
  let mut defs := #[]
  let mut boundary := #[]
  -- Each local declaration contributes its outgoing edges just once.
  let mut i := 0
  while i < queue.size do
    let n := queue[i]!
    i := i + 1
    let some d := idx[n]? | boundary := boundary.push n; continue
    let lock := lockDecl d strong
    defs := defs.push lock
    for dep in lock.references do
      if seen.contains dep then continue
      seen := seen.insert dep
      queue := queue.push dep
  let statementHash := print root (if isSpec then "value" else "type") strong
  if statementHash.isEmpty then throw s!"no fingerprint for {source}"
  return {
    schema := if strong then 3 else 1, question, source, target
    statement := str root (if isSpec then "expectedType" else "type")
    statementHash
    definitions := defs.qsort (·.name < ·.name)
    boundary := sorted boundary
    required := #[], forbidden := #[] }

def probe (idx : Index) (name : String) (strong : Bool := true) : Except String Probe := do
  let some d := idx[name]? | throw s!"Probe {name} is outside scope or missing."
  let .ok result := d.getObjValAs? Bool "probeResult" |
    throw s!"Probe {name} must be a closed Bool definition that reduces to true or false."
  return { name, module := str d "module", expression := str d "value",
           expressionHash := print d "value" strong, result }

def parse (j : Json) : Except String Spec := do
  let version ← j.getObjValAs? Nat "schema"
  let input := if version == 1 && !(← j.getObj?).contains "probes" then
    Json.mergeObj j (Json.mkObj [("probes", Json.arr #[])]) else j
  let spec : Spec ← fromJson? input
  if !(version == 3 || (version == 1 && spec.probes.isEmpty) ||
        (version == 2 && !spec.probes.isEmpty)) ||
      spec.target.isEmpty || spec.statement.isEmpty ||
      spec.statementHash.isEmpty || spec.source.isEmpty then
    throw "invalid contract or unsupported schema"
  -- A weak hash must not pass for a strong one under a new schema number.
  if strong version && (#[spec.statementHash] ++ spec.definitions.map (·.typeHash) ++
      (spec.definitions.map (·.valueHash)).filter (!·.isEmpty) ++
      spec.probes.map (·.expressionHash)).any (!·.startsWith "sha256:") then
    throw "schema 3 needs a SHA-256 fingerprint for every entry"
  if (sorted (spec.probes.map (·.name))).size != spec.probes.size then
    throw "duplicate probe name"
  for p in spec.probes do
    if p.name.isEmpty || p.module.isEmpty || p.expression.isEmpty || p.expressionHash.isEmpty then
      throw "incomplete probe"
  let keys := (← (toJson spec).getObj?)
  for (k, _) in (← j.getObj?) do
    if !keys.contains k then throw s!"unknown contract field {k}"
  if spec.required.any spec.forbidden.contains then
    throw "a dependency cannot be both required and forbidden"
  if (sorted (spec.definitions.map (·.name))).size != spec.definitions.size then
    throw "duplicate definition in contract"
  return spec

def issue (target code message evidence : String) (path : Array String := #[]) : Json :=
  Json.mkObj [("code", toJson code), ("message", toJson message),
    ("evidence", toJson evidence), ("severity", toJson "error"),
    ("declaration", toJson (path.back?.getD target)),
    ("path", toJson (if path.isEmpty then #[target] else path))]

def tracePath (report : Json) (name : String) : Array String := Id.run do
  let parents := report.getObjValD "parents"
  let target := str report "target"
  let mut path := #[name]
  let mut n := name
  for _ in [:(strings report "active").size + 1] do
    if n == target then return path.reverse
    n := str (parents.getObjValD n) "from"
    if n == "" then break
    path := path.push n
  return #[target]

def check (idx : Index) (report : Json) (spec : Spec) : Except String (Array Json) := do
  let target := str report "target"
  let strong := strong spec.schema
  let now ← freeze idx target target "" strong
  let mut found := #[]
  -- Probe observations are independent evidence, not dependency edges.
  for p in spec.probes do
    match probe idx p.name strong with
    | .error reason =>
      found := found.push (issue target "PROBE_UNAVAILABLE" reason p.name)
    | .ok actual =>
      if actual.module != p.module || actual.expressionHash != p.expressionHash ||
          actual.expression != p.expression then
        found := found.push (issue target "PROBE_CHANGED"
          s!"The reviewed test {p.name} itself changed."
          s!"expected {p.module}: {p.expression} | found {actual.module}: {actual.expression}")
      -- Changing a synthesized Decidable argument can also change the term.
      -- Record both facts rather than hiding the lost input.
      if actual.result != p.result then
        found := found.push (issue target "PROBE_RESULT_CHANGED"
          s!"The result of {p.name} changed."
          s!"{p.expression} | reviewed {p.result}, found {actual.result}")
  if target != spec.target then
    found := found.push (issue target "TARGET_CHANGED"
      "The contract names another theorem." s!"expected {spec.target}, checked {target}")
  if now.statementHash != spec.statementHash || now.statement != spec.statement then
    found := found.push (issue target "STATEMENT_CHANGED"
      "The formal statement differs from the reviewed claim."
      s!"expected {spec.statement} [{spec.statementHash}] | found {now.statement} [{now.statementHash}]")
  let old := Std.HashSet.ofArray (spec.definitions.map (·.name))
  let locks := Std.HashMap.ofList (now.definitions.toList.map fun d => (d.name, d))
  for d in spec.definitions do
    let some cur := locks[d.name]? |
      found := found.push (issue target "DEFINITION_MISSING"
        "A reviewed declaration left the statement or audit scope." d.name)
      continue
    if cur != d then
      found := found.push (issue target "DEFINITION_CHANGED"
        s!"The statement relies on a changed declaration, {d.name}."
        s!"expected {(toJson d).compress} | found {(toJson cur).compress}" (tracePath report d.name))
  for d in now.definitions do
    if !old.contains d.name then
      found := found.push (issue target "NEW_DEFINITION"
        "A new declaration occurs under the statement." d.name (tracePath report d.name))
  if spec.boundary != now.boundary then
    found := found.push (issue target "BOUNDARY_CHANGED"
      "The statement crosses a different audit boundary."
      s!"expected {spec.boundary} | found {now.boundary}")
  let seen := Std.HashSet.ofArray (strings report "active" ++ strings report "external" ++
    strings report "axioms")
  for n in spec.required do
    if !seen.contains n then
      found := found.push (issue target "MISSING_REQUIRED"
        "A required dependency is absent from the observed graph." n)
  for n in spec.forbidden do
    if seen.contains n then
      found := found.push (issue target "FORBIDDEN_DEPENDENCY"
        s!"The proof reaches a forbidden declaration, {n}." n (tracePath report n))
  return found

end Contract
