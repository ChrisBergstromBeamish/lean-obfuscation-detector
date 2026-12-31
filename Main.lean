import Audit
import Extractor
import Contract
import Quality

open Lean Contract

namespace Driver

def usage := "lean-audit 0.4.0
  lean-audit check MODULE THEOREM [--expect CLAIM] [--contract FILE] [--scope PREFIX]
                   [--allow-external PREFIX] [--quality FILE] [--focus NAME] [--strict] [--limit N] [--json]
  lean-audit semantic MODULE FINAL QUESTION_FILE CERTIFICATE_FILE [--scope PREFIX]
                   [--allow-external PREFIX] [--json] [--limit N]
  lean-audit freeze MODULE SOURCE NEW_FILE [--as THEOREM] [--scope PREFIX]
                    [--question TEXT] [--probe CLOSED_BOOL]
  lean-audit export MODULE [--scope PREFIX]
Run inside lake env after building the module. Supply fully qualified names.
SOURCE is a reviewed theorem or a closed definition of type Prop.
Repeat --scope to inspect imports. Strict requires a claim. External modules
outside Init require explicit --allow-external PREFIX in strict mode.
Semantic always runs strict checks on both independently frozen contracts.
Export prints JSON.
Exit codes  0 within policy  |  1 findings block  |  2 usage or runtime error"

structure Options where
  scopes : List String := []
  allowed : List String := []
  probes : List String := []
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
  | "--allow-external" :: s :: rest =>
    if cmd != "check" || s.isEmpty || s.startsWith "--" then
      throw "--allow-external requires a trusted module prefix with check"
    options cmd rest { cfg with allowed := s :: cfg.allowed }
  | "--probe" :: s :: rest =>
    if cmd != "freeze" || s.isEmpty || s.startsWith "--" || cfg.probes.contains s then
      throw "use each --probe NAME once with freeze"
    options cmd rest { cfg with probes := s :: cfg.probes }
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

def loadGraph (mod : String) (cfg : Options) (candidate : String := "")
    (semantic : Option SemanticReview.Request := none) (digests : Bool := true) : IO Json := do
  let graph ← AuditExport.exportGraph mod (mod :: cfg.scopes)
    (cfg.expected.map fun n => (candidate, n)) candidate cfg.probes semantic digests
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
  let probes ← cfg.probes.reverse.toArray.mapM fun name => checked (Contract.probe idx name)
  let output := toJson {spec with probes}
  let _ ← checked (Contract.parse output)
  let h ← IO.FS.Handle.mk file .writeNew
  h.putStrLn output.pretty
  h.flush
  IO.println s!"Review {file} before use. Target {spec.target}\n{spec.statement}"
  for p in probes do IO.println s!"Boundary test {p.name} is {p.result}. {p.expression}"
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

def buildReport (mod target : String) (cfg : Options) (spec? : Option Spec)
    (plan? : Option Quality.Plan) (graph : Json) : IO Json := do
  let probes := (spec?.map (·.probes)).getD #[]
  let idx := index graph
  let some root := idx[target]? | throw <| IO.userError s!"unknown target {target} in scope"
  if str root "kind" != "theorem" then
    throw <| IO.userError s!"{target} has kind {str root "kind"}. Supply a theorem."
  let reviewRoots := (cfg.expected.toList ++ cfg.probes.filter idx.contains).toArray
  let raw ← checked (Audit.run graph target reviewRoots)
  let focus ← cfg.focus.reverse.mapM (explain idx raw)
  let policy ← match spec? with
    | some spec => checked (Contract.check idx raw spec)
    | none => pure #[]
  let observations := probes.map fun p => Json.mkObj [
    ("reviewed", toJson p), ("observed", toJson
      (Contract.probe idx p.name (spec?.any (Contract.strong ·.schema))).toOption)]
  let mut findings := policy ++ rows raw "findings"
  if spec?.any (!Contract.strong ·.schema) then
    findings := findings.push (Json.mergeObj (issue target "WEAK_FINGERPRINT"
      "This contract holds 32-bit hashes, which can be forged. Freeze the reviewed source again."
      s!"contract schema {(spec?.map (·.schema)).getD 0}")
      (Json.mkObj [("severity", toJson "warning")]))
  for check in rows graph "goalChecks" do
    findings := findings.push (Json.mergeObj
      (issue target (str check "code") (str check "message") (str check "evidence"))
      (Json.mkObj [("severity", toJson "warning")]))
  -- Under strict review every non-Init origin needs a deliberate choice.
  -- A name prefix is policy only. Check the underlying package separately.
  let allowedModules := if cfg.strict || !cfg.allowed.isEmpty then
    ("Init" :: cfg.allowed.reverse).eraseDups else []
  let mut boundary := #[]
  let core := Std.HashSet.ofArray (strings graph "verifiedInit")
  let viaReview := Std.HashMap.ofList ((rows raw "reviewExternal").toList.map fun d =>
    (str d "name", strings d "path"))
  for n in strings raw "external" ++ (viaReview.keysArray.qsort (· < ·)) do
    let origin := str (graph.getObjValD "externalModules") n
    let allowed := if origin == "Init" || origin.startsWith "Init." then core.contains origin
      else cfg.allowed.any fun p => origin == p || origin.startsWith (p ++ ".")
    boundary := boundary.push (n, toJson origin)
    if !allowedModules.isEmpty && !allowed then
      findings := findings.push (issue target "UNREVIEWED_MODULE"
        "This path leaves the reviewed modules. Expand --scope or verify its origin."
        s!"{n} | module {if origin.isEmpty then "(unknown)" else origin}"
        (viaReview[n]?.getD (tracePath raw n)))
  -- An exploratory scan is useful, but cannot pass strict claim review.
  if cfg.strict && cfg.expected.isNone && spec?.isNone && plan?.isNone then
    findings := findings.push (issue target "CLAIM_UNCHECKED"
      "Strict review needs an independent --expect or frozen --contract." (str root "type"))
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
    ("externalModules", Json.mkObj boundary.toList), ("leanVersion", toJson Lean.versionString),
    ("allowedExternal", toJson allowedModules),
    ("statement", root.getObjValD "type"), ("line", root.getObjValD "line"),
    ("focus", toJson focus),
    ("expected", toJson cfg.expected), ("typeMatches", graph.getObjValD "typeMatches"),
    ("binders", root.getObjValD "binders"), ("conclusion", root.getObjValD "conclusion"),
    ("probes", Json.arr observations),
    ("contract", toJson verdict), ("question", toJson ((spec?.map (·.question)).getD "")),
    ("strict", toJson cfg.strict), ("status", toJson status), ("summary", summary),
    ("findings", Json.arr enriched)]
  let report := if plan?.isSome then Json.mergeObj report (Json.mkObj [("quality",quality)]) else report
  return report

def checkTarget (mod target : String) (cfg : Options) : IO UInt32 := do
  let spec? ← cfg.contract.mapM readSpec
  let plan? ← cfg.quality.mapM fun file => do
    let j ← checked (Json.parse (← IO.FS.readFile file))
    checked (Quality.parse j target)
  let probes := (spec?.map (·.probes)).getD #[]
  let cfg := {cfg with scopes := (plan?.map (·.inspect.toList)).getD [] ++ cfg.scopes,
                       probes := (probes.map (·.name)).toList}
  let graph ← loadGraph mod cfg target none spec?.isSome
  let report ← buildReport mod target cfg spec? plan? graph
  if cfg.json then IO.println report.compress else human report cfg.limit
  return if str report "status" == "BLOCK" then 1 else 0

/-- Check the original independently reviewed definition as well as the
    theorem. Contract.check on its own compares only the target. -/
private def sourceMatch (idx : Index) (spec : Spec) : IO Bool := do
  let some d := idx[spec.source]? | return false
  if str d "kind" != "def" || (str d "expectedType").isEmpty then return false
  let live ← checked (Contract.freeze idx spec.source spec.target "")
  return live.statement == spec.statement && live.statementHash == spec.statementHash &&
    live.definitions == spec.definitions && live.boundary == spec.boundary

/-- Does one declaration use another, directly or through others in scope? -/
private def reaches (idx : Index) (start goal : String) : Bool := Id.run do
  let mut queue := #[start]
  let mut seen := Std.HashSet.ofArray queue
  let mut i := 0
  while i < queue.size do
    let some d := idx[queue[i]!]? | i := i + 1; continue
    i := i + 1
    for n in strings d "typeDeps" ++ strings d "valueDeps" ++ strings d "ctors" do
      if n == goal then return true
      if !seen.contains n then
        seen := seen.insert n
        queue := queue.push n
  return false

private def strictOptions (cfg : Options) (s : Spec) : Options :=
  { cfg with strict := true, expected := some s.source,
             probes := (s.probes.map (·.name)).toList }

def semanticTarget (mod target questionFile bridgeFile : String) (args : List String) : IO UInt32 := do
  let cfg ← checked (options "check" args)
  if cfg.expected.isSome || cfg.contract.isSome || cfg.quality.isSome || !cfg.focus.isEmpty then
    throw <| IO.userError "semantic accepts two contract paths, --scope, --allow-external, --strict, --limit and --json"
  let q ← readSpec questionFile
  let b ← readSpec bridgeFile
  if target != q.target || (sorted #[q.target, q.source, b.target, b.source]).size != 4 then
    throw <| IO.userError "provide the compact target and four distinct declaration names"
  unless Contract.strong q.schema && Contract.strong b.schema do
    throw <| IO.userError "semantic needs contracts with SHA-256 fingerprints. Freeze both sources again"
  let req : SemanticReview.Request := ⟨target, q.source, b.target, b.source⟩
  let qc := strictOptions cfg q
  let bc := strictOptions cfg b
  let graph ← loadGraph mod { qc with probes := (qc.probes ++ bc.probes).eraseDups } target (some req)
  let idx := index graph
  let metaData := graph.getObjValD "semanticData"
  let binding := metaData.getObjValD "binding"
  let bridgeGraph := Json.mergeObj graph metaData
  let main ← buildReport mod target qc (some q) none graph
  let cert ← buildReport mod b.target bc (some b) none bridgeGraph
  let qCurrent ← sourceMatch idx q
  let bCurrent ← sourceMatch idx b
  let missing := (strings binding "requiredScope").filter (!idx.contains ·)
  let ok := str main "status" == "NO_FLAGS" && str cert "status" == "NO_FLAGS" &&
    str binding "code" == "BOUND" && qCurrent && bCurrent && missing.isEmpty
  let status := if ok then "NO_FLAGS" else "BLOCK"
  -- State the open questions in every report, a clean one included.
  let mut open_ := #["Whether the compact model and the objective state the original problem.",
    "Whether both models leave out the same case.",
    "Whether the expansion adds anything to the compact model."]
  if reaches idx (str binding "expanded") (str binding "compact") then
    open_ := open_.push "The expansion is built from the compact model itself."
  if q.probes.isEmpty && b.probes.isEmpty then
    open_ := open_.push "No boundary inputs were frozen. Add them with --probe when freezing."
  if !cfg.allowed.isEmpty then
    open_ := open_.push s!"Modules trusted without inspection: {", ".intercalate cfg.allowed.reverse}"
  if str binding "expansion" == "undecided" then
    open_ := open_.push "Whether the two models are the same by definition. The comparison was too long."
  let report := Json.mkObj [
    ("schema", toJson 1), ("mode", toJson "semantic"), ("status", toJson status),
    ("notChecked", toJson open_),
    ("strict", toJson true), ("binding", binding), ("missingScope", toJson missing),
    ("questionSourceMatched", toJson qCurrent), ("bridgeSourceMatched", toJson bCurrent),
    ("answer", main), ("certificate", cert)]
  if cfg.json then IO.println report.compress else
    IO.println s!"{status}  semantic | {str binding "code"}  {str binding "message"}"
    IO.println s!"Frozen sources: question {qCurrent}, bridge {bCurrent}"
    if !missing.isEmpty then IO.println s!"Missing --scope coverage: {missing}"
    human main cfg.limit
    human cert cfg.limit
    IO.println "Not checked, for the reviewer"
    for line in open_ do IO.println s!"  {line}"
  return if ok then 0 else 1

def dispatch (args : List String) : IO UInt32 := do
  match args with
  | ["--version"] => IO.println "lean-audit 0.4.0"; return 0
  | ["--help"] | ["-h"] => IO.println usage; return 0
  | "semantic" :: mod :: target :: q :: b :: rest =>
    semanticTarget mod target q b rest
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
