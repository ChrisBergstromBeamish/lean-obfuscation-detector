import Audit
import Extractor
import Contract
import Quality

open Lean Contract

namespace Driver

def usage := "lean-audit 0.1.0
  lean-audit check MODULE THEOREM [--expect CLAIM] [--contract FILE] [--scope PREFIX]
                   [--quality FILE] [--focus NAME] [--strict] [--limit N] [--json]
  lean-audit freeze MODULE SOURCE NEW_FILE [--as THEOREM] [--scope PREFIX]
                    [--question TEXT]
  lean-audit export MODULE [--scope PREFIX]
Run inside lake env after building the module. Supply fully qualified names.
SOURCE is a reviewed theorem or a closed definition of type Prop.
Repeat --scope to follow additional imported modules. Export prints JSON.
Exit codes  0 within policy  |  1 findings block  |  2 usage or runtime error"

structure Options where
  scopes : List String := []
  focus : List String := []
  contract : Option String := none
  quality : Option String := none
  expected : Option String := none
  strict : Bool := false
  json : Bool := false
  limit : Nat := 5
  question : String := ""
  asName : Option String := none

def options (cmd : String) (args : List String) (cfg : Options := {}) : Except String Options := do
  match args with
  | [] => return cfg
  | "--scope" :: s :: rest => options cmd rest { cfg with scopes := s :: cfg.scopes }
  | "--focus" :: s :: rest =>
    if cmd != "check" then throw "--focus is a check flag"
    options cmd rest { cfg with focus := s :: cfg.focus }
  | "--json" :: rest =>
    if cmd != "check" then throw "--json is a check flag"
    options cmd rest { cfg with json := true }
  | "--strict" :: rest =>
    if cmd != "check" then throw "--strict is a check flag"
    options cmd rest { cfg with strict := true }
  | "--limit" :: n :: rest =>
    let some k := n.toNat? | throw "--limit requires a nonnegative integer"
    if cmd != "check" then throw "--limit is a check flag"
    options cmd rest { cfg with limit := k }
  | "--quality" :: p :: rest =>
    if cmd != "check" || cfg.quality.isSome then throw "use one --quality with check"
    options cmd rest { cfg with quality := some p }
  | "--contract" :: p :: rest =>
    if cmd != "check" || cfg.contract.isSome then throw "use one --contract with check"
    options cmd rest { cfg with contract := some p }
  | "--expect" :: n :: rest =>
    if cmd != "check" || cfg.expected.isSome then throw "use one --expect with check"
    options cmd rest { cfg with expected := some n }
  | "--question" :: q :: rest =>
    if cmd != "freeze" then throw "--question is a freeze flag"
    options cmd rest { cfg with question := q }
  | "--as" :: n :: rest =>
    if cmd != "freeze" || cfg.asName.isSome then throw "use one --as with freeze"
    options cmd rest { cfg with asName := some n }
  | arg :: _ => throw s!"unknown or incomplete option {arg}\n{usage}"

def checked {α : Type} (x : Except String α) : IO α :=
  match x with
  | .ok a => pure a
  | .error err => throw (IO.userError err)

def readSpec (file : String) : IO Spec := do
  let j ← checked (Json.parse (← IO.FS.readFile file))
  checked (Contract.parse j)

def loadGraph (mod : String) (cfg : Options) (candidate : String := "") : IO Json := do
  let graph ← AuditExport.exportGraph mod (mod :: cfg.scopes)
    (cfg.expected.map fun n => (candidate, n))
  let ds := rows graph "declarations"
  for scope in cfg.scopes do
    unless ds.any (fun d => str d "module" == scope || (str d "module").startsWith (scope ++ ".")) do
      throw <| IO.userError s!"scope {scope} has no declarations in this import"
  return graph

def saveSpec (mod source file : String) (cfg : Options) : IO UInt32 := do
  if ← System.FilePath.pathExists file then
    throw <| IO.userError s!"refusing to overwrite {file}"
  let graph ← loadGraph mod cfg
  let idx := index graph
  if cfg.asName.isNone && str (idx[source]?.getD Json.null) "expectedType" != "" then
    throw <| IO.userError "supply --as THEOREM for a definition of type Prop"
  let spec ← checked (Contract.freeze idx source (cfg.asName.getD source) cfg.question)
  let _ ← checked (Contract.parse (toJson spec))
  let h ← IO.FS.Handle.mk file .writeNew
  h.putStrLn (toJson spec).pretty
  h.flush
  IO.println s!"Review {file} before use. Target {spec.target}\n{spec.statement}"
  return 0

def short (s : String) (cap : Nat := 220) : String :=
  let line := (s.replace "\n" " ").replace "\r" ""
  if line.length > cap then (line.take cap).copy ++ "…" else line

def explain (idx : Index) (report : Json) (name : String) : IO Json := do
  let some d := idx[name]? | throw <| IO.userError s!"{name} not in scope. Check the name or add --scope."
  let active := (strings report "active").contains name
  let inType := (strings report "typeReachable").contains name
  let inBody := (strings report "bodyReachable").contains name
  let role := if !active then "inactive" else if name == str report "target" then "target"
    else if inType && inBody then "statement and body" else if inType then "statement"
    else if inBody then "body" else "value"
  let path := if active then tracePath report name else #[]
  let value := str d "value"
  let children := strings d "ctors"
  let detail := if !value.isEmpty then value else if !children.isEmpty then
    String.intercalate " | " (children.toList.map fun c => c ++ " : " ++ str (idx[c]?.getD Json.null) "type")
    else str d "type"
  return Json.mkObj [("name", toJson name), ("role", toJson role), ("path", toJson path),
    ("module", d.getObjValD "module"), ("line", d.getObjValD "line"),
    ("type", d.getObjValD "type"), ("detail", toJson detail)]

def human (report : Json) (limit : Nat) : IO Unit := do
  let summary := report.getObjValD "summary"
  let num := fun k => (summary.getObjValD k).compress
  IO.println s!"{str report "status"}  {str report "target"}  |  contract {str report "contract"}"
  if str report "expected" != "" then
    IO.println s!"Kernel type match for {str report "expected"}  {(report.getObjValD "typeMatches").compress}"
  IO.println (short (str report "statement"))
  let q := report.getObjValD "quality"
  if str q "generality" != "" then
    IO.println s!"Claim {str q "generality"}  |  helper scope {str q "scope"}  |  elegance {str q "elegance"}"
  IO.println s!"{num "errors"} errors, {num "warnings"} warnings, {num "active"} active, {num "inactive"} outside this proof, {num "external"} outside scope"
  let axioms := strings report "axioms"
  if !axioms.isEmpty then IO.println ("Axioms  " ++ short (String.intercalate ", " axioms.toList))
  for f in rows report "focus" do
    IO.println s!"{str f "name"}  [{str f "role"}]  {str f "module"} line {(f.getObjValD "line").compress}"
    if !(strings f "path").isEmpty then
      IO.println s!"  {short (String.intercalate " → " (strings f "path").toList)}"
    IO.println s!"  {short (str f "detail")}"
  let fs := (rows report "findings").filter (str · "severity" != "info")
  for f in fs[:limit] do
    IO.println s!"{str f "code"}  {short (str f "message")}"
    IO.println s!"  {short (String.intercalate " → " (strings f "path").toList)}"
    IO.println s!"  {short (str f "evidence")}"
  if fs.size > limit then IO.println s!"{fs.size - limit} more. Use --json for all findings."

def checkTarget (mod target : String) (cfg : Options) : IO UInt32 := do
  let spec? ← cfg.contract.mapM readSpec
  let plan? ← cfg.quality.mapM fun file => do
    let j ← checked (Json.parse (← IO.FS.readFile file))
    checked (Quality.parse j target)
  let cfg := {cfg with scopes := (plan?.map (·.inspect.toList)).getD [] ++ cfg.scopes}
  let graph ← loadGraph mod cfg target
  let idx := index graph
  let some root := idx[target]? | throw <| IO.userError s!"unknown target {target} in scope"
  if str root "kind" != "theorem" then
    throw <| IO.userError s!"{target} has kind {str root "kind"}. Supply a theorem."
  let raw ← checked (Audit.run graph target)
  let focus ← cfg.focus.reverse.mapM (explain idx raw)
  let policy ← match spec? with
    | some spec => checked (Contract.check idx raw spec)
    | none => pure #[]
  let mut findings := policy ++ rows raw "findings"
  let mut quality := Json.null
  if let some p := plan? then
    let (issues, result) ← checked (Quality.review p idx raw graph cfg.expected spec?.isSome policy.isEmpty)
    findings := findings ++ issues
    quality := result
  if let some expected := cfg.expected then
    let same ← checked (graph.getObjValAs? Bool "typeMatches")
    if !same then
      findings := #[issue target "TYPE_MISMATCH"
        s!"The theorem's type is not definitionally equal to {expected}."
        s!"required {expected} | found {str root "type"}"] ++ findings
  let errors := findings.filter (str · "severity" == "error")
  let warnings := findings.filter (str · "severity" == "warning")
  let info := findings.filter (str · "severity" == "info")
  let blocked := !errors.isEmpty || (cfg.strict && !warnings.isEmpty)
  let status := if blocked then "BLOCK" else if !warnings.isEmpty then "REVIEW" else "NO_FLAGS"
  let verdict := if spec?.isNone then "unchecked" else if policy.isEmpty then "matched" else "failed"
  let summary := Json.mkObj [
    ("errors", toJson errors.size), ("warnings", toJson warnings.size),
    ("active", toJson (strings raw "active").size), ("inactive", toJson (strings raw "inactive").size),
    ("external", toJson (strings raw "external").size)]
  let enriched := (errors ++ warnings ++ info).map fun f =>
    let d := idx[str f "declaration"]?.getD Json.null
    Json.mergeObj f <| Json.mkObj [("module", d.getObjValD "module"), ("line", d.getObjValD "line")]
  let report := Json.mergeObj raw <| Json.mkObj [
    ("schema", toJson 1), ("module", toJson mod), ("scopes", toJson (mod :: cfg.scopes.reverse)),
    ("statement", root.getObjValD "type"), ("line", root.getObjValD "line"),
    ("focus", toJson focus),
    ("expected", toJson cfg.expected), ("typeMatches", graph.getObjValD "typeMatches"),
    ("binders", root.getObjValD "binders"), ("conclusion", root.getObjValD "conclusion"),
    ("contract", toJson verdict), ("question", toJson ((spec?.map (·.question)).getD "")),
    ("strict", toJson cfg.strict), ("status", toJson status), ("summary", summary),
    ("findings", Json.arr enriched)]
  let report := if plan?.isSome then Json.mergeObj report (Json.mkObj [("quality",quality)]) else report
  if cfg.json then IO.println report.compress else human report cfg.limit
  return if blocked then 1 else 0

def dispatch (args : List String) : IO UInt32 := do
  match args with
  | ["--help"] | ["-h"] => IO.println usage; return 0
  | "check" :: mod :: target :: rest =>
    checkTarget mod target (← checked <| options "check" rest)
  | "freeze" :: mod :: source :: file :: rest =>
    saveSpec mod source file (← checked <| options "freeze" rest)
  | "export" :: mod :: rest =>
    let graph ← loadGraph mod (← checked <| options "export" rest)
    IO.println graph.compress
    return 0
  | _ => throw (IO.userError usage)

end Driver

def main (args : List String) : IO UInt32 := do
  try Driver.dispatch args
  catch e =>
    IO.eprintln s!"lean-audit error  {e}"
    return 2
