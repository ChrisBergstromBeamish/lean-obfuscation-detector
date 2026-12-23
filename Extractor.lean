import Lean

/-!
Read the private view of a built Lean environment. Scope prefixes refer to module
names, independently of the namespaces used by the author. Edges are taken from
kernel expressions before pretty printing, including implicit arguments.
-/

open Lean Meta

namespace AuditExport

private def sortedNames (ns : Array Name) : Array String :=
  (ns.map (·.toString)).qsort (· < ·)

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

private def describe (mod : Name) (ci : ConstantInfo) : MetaM Json := do
  let env ← getEnv
  let n := ci.name
  let inst := isInstanceCore env n
  let kind := kindOf env ci inst
  let value? := ci.value? (allowOpaque := true)
  let (count, body?) := splitValue value? ci.type.getForallArity
  let identityBinder : Int := match body? with
    | some (.bvar idx) => Int.ofNat (count - 1 - idx)
    | _ => -1
  let (binders, conclusion, conclusionDeps) ← describeType ci.type count body?
  let ctors : List String := match ci with
    | .inductInfo info => info.ctors.map toString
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
  let preview := if display.length > 2048 then (display.take 2048).copy ++ "…" else display
  return Json.mkObj [
    ("name", toJson n.toString),
    ("module", toJson mod.toString),
    ("kind", toJson kind),
    ("line", toJson line),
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
    ("axioms", toJson (sortedNames (← collectAxioms n))),
    ("binders", Json.arr binders),
    ("expectedBinders", Json.arr expectedBinders),
    ("conclusion", toJson conclusion),
    ("conclusionDeps", toJson conclusionDeps),
    ("fields", toJson (fields.map (·.toString))),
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
    (compare? : Option (String × String) := none) : IO Json := do
  let root ← parseModule target
  let scopes ← if scopes.isEmpty then pure [root] else scopes.mapM parseModule
  initSearchPath (← findSysroot)
  -- Keep any messages from imported initializers off the JSON channel.
  IO.withStdout (← IO.getStderr) do
    -- As with Lean elaboration, import trusted artifacts only.
    unsafe enableInitializersExecution
    let env ← importModules #[{ module := root }] {} (loadExts := true) (level := .private)
    let same? ← compare?.mapM (fun (candidate, expected) => compareGoal env candidate expected)
    let ctx : Core.Context := { fileName := target, fileMap := default, maxRecDepth := 4096 }
    let mut rows := #[]
    for mod in env.header.moduleNames, data in env.header.moduleData, idx in [:env.header.moduleNames.size] do
      unless scopes.any (·.isPrefixOf mod) do continue
      for ci in data.constants.qsort (fun a b => Name.lt a.name b.name) do
        -- A shared auxiliary declaration can be present in several modules.
        if (env.getModuleIdxFor? ci.name).map (·.toNat) != some idx then continue
        let (row, _, _) ← (describe mod ci).toIO ctx { env }
        rows := rows.push row
    return Json.mkObj [
      ("schema", toJson 1),
      ("typeMatches", toJson same?),
      ("module", toJson root.toString),
      ("declarations", Json.arr rows)]

end AuditExport
