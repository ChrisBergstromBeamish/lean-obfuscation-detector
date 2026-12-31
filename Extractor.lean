import Lean
import SemanticReview
import Fingerprint

/-!
Read the private view of a built Lean environment. Scope prefixes refer to module
names, independently of the namespaces used by the author. Edges are taken from
kernel expressions before pretty printing, including implicit arguments.
-/

open Lean Meta

namespace AuditExport

open Fingerprint (nameText)

private def sortedNames (ns : Array Name) : Array String :=
  (ns.map nameText).qsort (· < ·)

private def deps (e : Expr) : Array String :=
  sortedNames e.getUsedConstants

private def render (e : Expr) : MetaM String := do
  return (← ppExpr e).pretty 120

/-- Strip only matching outer lambdas. A binder with no corresponding lambda
    (e.g. an eta-short proof) is conservatively treated as used. Occurrence
    in a later binder's type alone is not use in the proof body. -/
private def splitValue (value? : Option Expr) (arity : Nat) : Nat × Option Expr := Id.run do
  let some value := value? | return (0, none)
  let mut body := value
  let mut count := 0
  for _ in [:arity] do
    let .lam _ _ b _ := body.consumeMData | break
    body := b
    count := count + 1
  return (count, some body.consumeMData)

private def describeType (type : Expr) (count : Nat) (body? : Option Expr) :
    MetaM (Array Json × String × Array String) :=
  forallTelescope type fun xs tail => do
    let mut binders := #[]
    for x in xs, i in [:xs.size] do
      let decl ← x.fvarId!.getDecl
      let prop ← isProp decl.type
      let used := i >= count || body?.any (·.hasLooseBVar (count - 1 - i))
      let same := prop && used && Kernel.isDefEqGuarded (← getEnv) (← getLCtx) decl.type tail
      binders := binders.push <| Json.mkObj [
        ("name", toJson decl.userName.eraseMacroScopes.toString),
        ("type", toJson (← render decl.type)),
        ("typeDeps", toJson (deps decl.type)),
        ("prop", toJson prop),
        ("sameAsGoal", toJson same),
        ("used", toJson used),
        ("instance", toJson decl.binderInfo.isInstImplicit)]
    return (binders, ← render tail, deps tail)

private def kindOf (env : Environment) (ci : ConstantInfo) (inst : Bool) : String :=
  -- A Prop-valued field can be stored as a theorem.
  if env.isProjectionFn ci.name then "projection" else
  match ci with
  | .thmInfo _ => if inst then "instance" else "theorem"
  | .axiomInfo _ => "axiom"
  | .opaqueInfo _ => "opaque"
  | .defnInfo _ => if inst then "instance" else "def"
  | .inductInfo _ => if isStructure env ci.name then "structure" else "inductive"
  | .ctorInfo _ => "ctor"
  | _ => "other"

private def generated (env : Environment) (ci : ConstantInfo) : MetaM Bool := do
  if ci matches .recInfo _ then return true
  if isAuxRecursor env ci.name || isNoConfusion env ci.name then return true
  if (privateToUserName ci.name).isInternal then return true
  return ← isMatcher ci.name

/-- Check transparent predicate definitions at arbitrary arguments, including
    those whose function type is an abbreviation. No sample points or printed
    tokens are involved. A positive result is a reason to inspect its role. -/
private def predicateShape (ci : ConstantInfo) : MetaM String := do
  let .defnInfo info := ci | return ""
  forallTelescopeReducing ci.type (whnfType := true) fun xs tail => do
    unless tail.isProp do return ""
    let env ← getEnv
    let ctx ← getLCtx
    let .ok value := Kernel.whnf env ctx (mkAppN info.value xs) |
      return "unchecked"
    if value.isConstOf ``True then return "True"
    if value.isConstOf ``False then return "False"
    if value.isAppOfArity ``Eq 3 || value.isAppOfArity ``Iff 2 then
      match Kernel.isDefEq env ctx value.appFn!.appArg! value.appArg! with
      | .ok true => return "reflexive"
      | .error _ => return "unchecked"
      | .ok false => return ""
    return ""

/-- Examine the goal as applied. For example a nonconstant relation can
    become reflexive at the specific arguments supplied by the statement.
    Keep equality operands syntactic here to avoid classifying every theorem
    proved by computation as a copy. Inspect only the requested theorem. -/
private def inspectGoal (type : Expr) : MetaM (Array Json) :=
  forallTelescopeReducing type (whnfType := true) fun xs tail => do
    let mut flags := #[]
    let env ← getEnv
    let ctx ← getLCtx
    let types ← xs.mapM inferType
    for ty in types, i in [:types.size] do
      let .ok domain := Kernel.whnf env ctx ty |
        flags := flags.push (Json.mkObj [("code", toJson "DOMAIN_UNCHECKED"),
          ("message", toJson "Could not reduce a binder domain."), ("evidence", toJson (← render ty))])
        continue
      if domain.isConstOf ``False || domain.isConstOf ``Empty || domain.isConstOf ``PEmpty then
        flags := flags.push (Json.mkObj [("code", toJson "EMPTY_DOMAIN"),
          ("message", toJson "This binder has an empty domain. Check the intended quantifier."),
          ("evidence", toJson (← render ty))])
      -- Only an actual negation and a definitional match in the same
      -- telescope count. Nested disjunctions and branches are not premises.
      if let .forallE _ lhs rhs _ := domain then
        if rhs.isConstOf ``False then
          for pos in types, j in [:types.size] do
            if i != j && Kernel.isDefEqGuarded env ctx pos lhs then
              let evidence := (← render pos) ++ " | " ++ (← render ty)
              flags := flags.push (Json.mkObj [("code", toJson "CONTRADICTORY_GUARDS"),
                ("message", toJson "Two inputs require a condition and its negation."),
                ("evidence", toJson evidence)])
              break
    if tail.isConstOf ``True || ((tail.isAppOfArity ``Eq 3 || tail.isAppOfArity ``Iff 2) &&
        tail.appFn!.appArg! == tail.appArg!) then
      flags := flags.push (Json.mkObj [("code", toJson "TRIVIAL_CONCLUSION"),
        ("message", toJson "The goal reduces to True or compares identical expressions."),
        ("evidence", toJson (← render tail))])
    return flags

/-- Reduce reviewer-selected expressions in the kernel. An opaque
    or stuck result must remain distinguishable from false. -/
private def probeResult (ci : ConstantInfo) : MetaM Json := do
  let .defnInfo d := ci | return Json.null
  unless d.levelParams.isEmpty && d.type.isConstOf ``Bool do return Json.null
  let .ok value := Kernel.whnf (← getEnv) {} d.value | return Json.null
  if value.isConstOf ``Bool.true then return toJson true
  if value.isConstOf ``Bool.false then return toJson false
  return Json.null

private def describe (mod : Name) (ci : ConstantInfo) (auditTrust probe : Bool)
    (digests? : Option (IO.Ref Fingerprint.Cache)) : MetaM Json := do
  let env ← getEnv
  let n := ci.name
  let inst := isInstanceCore env n
  let kind := kindOf env ci inst
  let value? := ci.value? (allowOpaque := true)
  -- A single-target check needs one transitive axiom closure. A reusable
  -- export still includes the closure for every declaration.
  let axioms ← if auditTrust then do pure (sortedNames (← collectAxioms n)) else pure #[]
  let (count, body?) := splitValue value? ci.type.getForallArity
  let identityBinder : Int := match body? with
    | some (.bvar idx) => Int.ofNat (count - 1 - idx)
    | _ => -1
  let (binders, conclusion, conclusionDeps) ← describeType ci.type count body?
  let ctors : List String := match ci with
    | .inductInfo info => info.ctors.map nameText
    | _ => []
  let fields := if kind == "structure" then
    (getStructureFields env n).filterMap (getProjFnForField? env n) else #[]
  let line := ((← findDeclarationRanges? n).map (·.selectionRange.pos.line)).getD 0
  -- Only definitions receive a value preview. Keep the full proposition
  -- for a closed specification declared as "def expected : Prop := ...".
  let expected := kind == "def" && ci.type.isProp
  let expectedBinders ← if expected then do
    let some v := value? | pure #[]
    let (bs, _, _) ← describeType v 0 none
    pure bs
  else pure #[]
  let display ← match kind, value? with
    | "def", some v => if expected then render v else
      withOptions (fun o => pp.maxSteps.set o 600) (render v)
    | _, _ => pure ""
  let observation ← if probe then probeResult ci else pure Json.null
  let preview := if display.length > 2048 then (display.take 2048).copy ++ "…" else display
  -- Contracts compare these. A theorem's proof is never locked, also when it
  -- is an instance. The 32-bit hashes below group rows and read old contracts.
  let digests ← match digests? with
    | none => pure []
    | some cache =>
      let v ← match ci, value? with
        | .thmInfo _, _ | _, none => pure ""
        | _, some v => Fingerprint.expr cache v ci.levelParams
      pure [("typeDigest", toJson (← Fingerprint.expr cache ci.type ci.levelParams)), ("valueDigest", toJson v)]
  return Json.mkObj <| digests ++ [
    ("name", toJson (nameText n)),
    ("module", toJson (nameText mod)),
    ("kind", toJson kind),
    ("isProof", toJson (ci matches .thmInfo _)),
    ("line", toJson line),
    ("probeResult", observation),
    ("predicateShape", toJson (← predicateShape ci)),
    ("isGenerated", toJson (← generated env ci)),
    ("isEquation", toJson (← isEqnThm n)),
    ("isInstance", toJson inst),
    ("isClass", toJson (isClass env n)),
    ("type", toJson (← render ci.type)),
    ("typeHash", toJson (toString (hash ci.type))),
    ("valueHash", toJson ((value?.map fun v => toString (hash v)).getD "")),
    ("typeDeps", toJson (deps ci.type)),
    ("valueDeps", toJson ((value?.map deps).getD #[])),
    ("bodyDeps", toJson ((body?.map deps).getD #[])),
    ("identityBinder", toJson identityBinder),
    ("axioms", toJson axioms),
    ("binders", Json.arr binders),
    ("expectedBinders", Json.arr expectedBinders),
    ("conclusion", toJson conclusion),
    ("conclusionDeps", toJson conclusionDeps),
    ("fields", toJson (fields.map nameText)),
    ("ctors", toJson ctors),
    ("value", toJson preview),
    ("expectedType", toJson (if expected then display else ""))]

private def parseModule (s : String) : IO Name := do
  let some n := Syntax.decodeNameLit ("`" ++ s) |
    throw <| IO.userError s!"invalid module name '{s}'"
  if n.isAnonymous then throw <| IO.userError "empty module name"
  return n

private def compareGoal (env : Environment) (candidate expected : String) : IO Bool := do
  let some proof := env.find? (← parseModule candidate) |
    throw <| IO.userError s!"missing candidate {candidate}"
  let some goal := env.find? (← parseModule expected) |
    throw <| IO.userError s!"missing specification {expected}"
  unless goal.isDefinition && goal.type.isProp && goal.levelParams.isEmpty do
    throw <| IO.userError "--expect needs a closed 'def claim : Prop' without universe parameters"
  match Kernel.isDefEq env {} proof.type (mkConst goal.name) with
  | .ok same => return same
  | .error _ => throw <| IO.userError "kernel type comparison failed"

/-- Initialize Lean and read one import closure. Call once per process.
    An empty scope list defaults to the target's module prefix. -/
def exportGraph (target : String) (scopes : List String)
    (compare? : Option (String × String) := none) (checkName : String := "")
    (probes : List String := []) (semantic : Option SemanticReview.Request := none)
    (digests : Bool := false) : IO Json := do
  let root ← parseModule target
  let scopes ← if scopes.isEmpty then pure [root] else scopes.mapM parseModule
  let sysroot ← findSysroot
  initSearchPath sysroot
  -- Keep any messages from imported initializers off the JSON channel.
  IO.withStdout (← IO.getStderr) do
    -- As with Lean elaboration, import trusted artifacts only.
    unsafe enableInitializersExecution
    let env ← importModules #[{ module := root }] {} (loadExts := true) (level := .private)
    let same? ← compare?.mapM (fun (candidate, expected) => compareGoal env candidate expected)
    let ctx : Core.Context := { fileName := target, fileMap := default, maxRecDepth := 4096 }
    let goalChecks ← if checkName.isEmpty then pure #[] else do
      let some ci := env.find? (← parseModule checkName) |
        throw <| IO.userError s!"unknown target {checkName}"
      let (checks, _, _) ← (inspectGoal ci.type).toIO ctx { env }
      pure checks
    -- Both target reports use this exact import closure. Neither inherits
    -- a passing comparison or a transitive axiom list from the other.
    let semanticData ← match semantic with
      | none => pure Json.null
      | some r => do
        let matched ← compareGoal env r.certificate r.obligation
        let (binding, _, _) ← (SemanticReview.inspect r).toIO ctx { env }
        let some ci := env.find? (← parseModule r.certificate) |
          throw <| IO.userError "unknown certificate"
        let (checks, _, _) ← (inspectGoal ci.type).toIO ctx { env }
        pure (Json.mkObj [("typeMatches", toJson matched), ("goalChecks", Json.arr checks),
                          ("binding", binding)])
    let digests? ← if digests then some <$> IO.mkRef {} else pure none
    let mut owners : Std.HashMap String String := {}
    if let some (_, expected) := compare? then
      if let some idx := env.getModuleIdxFor? (← parseModule expected) then
        owners := owners.insert expected (nameText env.header.moduleNames[idx.toNat]!)
    let mut rows := #[]
    for mod in env.header.moduleNames, data in env.header.moduleData, idx in [:env.header.moduleNames.size] do
      unless scopes.any (·.isPrefixOf mod) do continue
      for ci in data.constants.qsort (fun a b => Name.lt a.name b.name) do
        -- A shared auxiliary declaration can be present in several modules.
        if (env.getModuleIdxFor? ci.name).map (·.toNat) != some idx then continue
        let text := nameText ci.name
        let (row, _, _) ← (describe mod ci (checkName.isEmpty || text == checkName ||
          semantic.any (fun r => text == r.certificate))
          (probes.contains text) digests?).toIO ctx { env }
        rows := rows.push row
        -- Map the real, compiled module name before converting names to text.
        if !checkName.isEmpty then
          let vals := (ci.value? (allowOpaque := true)).map (·.getUsedConstants) |>.getD #[]
          let cs := match ci with
            | .inductInfo info => info.ctors.toArray
            | _ => #[]
          for name in ci.type.getUsedConstants ++ vals ++ cs do
            let some owner := env.getModuleIdxFor? name | continue
            let origin := env.header.moduleNames[owner.toNat]!
            unless scopes.any (·.isPrefixOf origin) do
              owners := owners.insert (nameText name) (nameText origin)
    -- Only automatically trust Init modules resolved under this toolchain.
    -- An initializer has already run at import time. This is a scope check,
    -- never a sandbox for untrusted binaries.
    let lib ← getLibDir sysroot
    let mut verifiedInit := #[]
    for origin in (Std.HashSet.ofArray owners.valuesArray).toArray do
      unless origin == "Init" || origin.startsWith "Init." do continue
      let name ← parseModule origin
      let expected := modToFilePath lib name "olean"
      if ← expected.pathExists then
        let actual ← findOLean name
        if (← IO.FS.realPath actual) == (← IO.FS.realPath expected) then
          verifiedInit := verifiedInit.push origin
    let graph := Json.mkObj [
      ("verifiedInit", toJson (verifiedInit.qsort (· < ·))),
      ("schema", toJson 1),
      ("goalChecks", Json.arr goalChecks),
      ("externalModules", Json.mkObj (owners.toList.map fun (n,m) => (n, toJson m))),
      ("typeMatches", toJson same?),
      ("module", toJson (nameText root)),
      ("declarations", Json.arr rows)]
    if semantic.isSome then
      return Json.mergeObj graph (Json.mkObj [("semanticData", semanticData)])
    return graph

end AuditExport
