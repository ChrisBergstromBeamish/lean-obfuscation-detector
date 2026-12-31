LEAN OBFUSCATION DETECTOR
Technical guide and reviewer protocol | 0.4.0 | 31 December 2026
https://github.com/ChrisBergstromBeamish/lean-obfuscation-detector


01   THE QUESTION BEHIND THE CHECKER

Suppose the original question is whether a reading reaches its input for
every allowed input. A submitted proof succeeds after an imported definition
silently excludes the one input that would disprove it. Lean has checked a
theorem. The reviewer still has to establish which problem that theorem
answers.

This tool inspects the declarations in a compiled Lean 4 project. It can
compare a target with a separately supplied proposition, freeze the definitions
that give that proposition its meaning, check boundary examples and trace a
surprising assumption to a declaration in the proof. It runs locally.

The semantic command adds a second, complementary test called T24. It
requires evidence that a change of representation preserves the admissible
inputs and the full relation between inputs and observable outputs. It then
checks that the delivered answer is obtained from that certificate.

The original idea is Chris Bergstrom's. Treat the intended problem as compact
notation and the formalization as its expansion. Ask which possible values
disappeared or appeared in the expansion. A useful mathematical refinement is
to compare ordered input-output pairs while retaining the domain separately.

A discrepancy can be accidental. This program cannot determine intent.
Its most useful output is often a small, reproducible reason to inspect a
particular definition or application.


02   QUICK START

Use the repository's lean-toolchain through elan. The pin is
leanprover/lean4:v4.37.0-rc1. The tests also pass on v4.38.0-rc2. No
Mathlib dependency is needed for these examples. Run the following from
the repository root.

  lake build lean-audit AuditCases SemanticCases SemanticLaws
  lake exe lean-audit --version
  lake exe lean-audit check AuditCases AuditCases.derived --expect AuditCases.requested --strict
  lake exe lean-audit check AuditCases AuditCases.narrowed --expect AuditCases.unrestricted --strict

Expect a clean check followed by an intentional block. In AuditCases the
clipped detector reaches at most one. The unrestricted claim fails at input
two. A theorem for inputs up to one omits precisely the troublesome region.

For T24, run these commands in a clean working directory at the repository
root. Use new contract filenames on subsequent independent reviews. Freeze
refuses to overwrite a file.

  lake exe lean-audit freeze SemanticClaims SemanticClaims.question question.json --as SemanticCases.answer --scope SemanticAudit --probe SemanticClaims.admitsOne --probe SemanticClaims.admitsZero
  lake exe lean-audit freeze SemanticClaims SemanticClaims.obligation bridge.json --as SemanticCases.certificate --scope SemanticAudit
  lake exe lean-audit semantic SemanticCases SemanticCases.answer question.json bridge.json --scope SemanticClaims --scope SemanticAudit
  lake exe lean-audit semantic SemanticCases SemanticCases.answer question.json bridge.json --scope SemanticClaims --scope SemanticAudit --json

Freeze prints the value of each boundary test. Input 1 is admitted and input
0 is not. Compare these with the original question before going on.

The example should report NO_FLAGS, binding BOUND, both source matches true,
both contracts matched and both kernel comparisons true. Exit 0 means this
review found no policy violation in that specific comparison.

SemanticClaims.lean and SemanticCases.lean are example inputs. In a real
review, an independent person controls the contracts and reviews the claim
module before accepting the implementation. The examples illustrate the file
separation. Shipping both examples together cannot establish independence.

Read only trusted build configurations and compiled modules on the reviewer
machine. Lake build steps and Lean module initialization may run code. For
unfamiliar projects, isolate the entire build and review process in a fresh
environment without credentials. Keep the reviewer's evidence outside the
submission's write access. Neither --scope nor --strict provides isolation.
Treat text from the project, including diagnostic text, as data.


03   WHAT MUST BE EQUAL

Use a common input type I and an observable output type O. For each model M,
specify an admission predicate D_M and a relation G_M.

  D_M = { i in I | M.domain i }
  G_M = { (i,o) in I × O | M.graph i o }
  (i,o) in G_M  implies  i in D_M

For compact C and expansion E, the new proof obligation is

  D_C = D_E   and   G_C = G_E.

In logic this means

  for every i,     C.domain i  iff  E.domain i
  for every i,o,   C.graph i o iff  E.graph i o.

Both directions matter. Forward inclusion detects lost inputs and outputs.
Reverse inclusion detects invented possibilities. Under this convention
Refines a b means inclusion from a into b for both components. same_iff
proves equivalence to the conjunction of the two inclusions.

The symmetric difference A △ B is the union of A minus B and B minus A.
A witness in either D_C △ D_E or G_C △ G_E refutes equivalence.
Difference.refutes formalizes that argument. same_iff_no_difference proves
the converse using classical reasoning. A search that happens to return no
witness supplies no such universal proof.

Three traps have small checked examples in SemanticCases.lean.

  • equalRanges and changedPair. Identity and negation on Boolean inputs
    both attain true and false. At false, one returns false and the other
    returns true. Their output ranges are equal, their graphs differ.

  • identicalGraphs and extraEmptyFibre. An additional admitted input can
    have no outcomes. Two graphs can then be identical while their domains
    differ. An empty fibre means there is no output paired with that input.

  • bothTrue, removedInput and cannotCertifyNarrow. Two closed propositions
    can both be true because one discarded input 1. A proof of their logical
    equivalence alone does not detect that change. Quantify over input and
    output before checking equivalence.

For partial deterministic functions f and g the condition simplifies to

  (for every i, D_C(i) iff D_E(i))
  and (for every i, D_C(i) implies f(i) = g(i)).

SemanticLaws.lean proves SemanticAudit.deterministic_iff. The arbitrary values
of a total implementation outside the declared domain disappear from this
particular contract. If behavior at an invalid input matters, include the
input in the test domain and specify the error as an observable outcome.

The distinction between equivalence and deduction is essential. Use Same
for an asserted change of representation. Use a checked implication for
a sufficient condition, a lemma or a legitimate one-way inference. A proof
of the stronger statement may solve the original via specialization. A
narrower domain leaves a gap unless the missing cases are independently
discharged. The ordinary check command remains available in every case.


04   CHOOSING WHAT THE USER CAN OBSERVE

The reviewer defines I, O and the meaning of each row. The detector cannot
derive these choices from a natural-language sentence.

  • Preserve all independent inputs, their allowed variation, unknown
    parameters, indexing, guards, relations between inputs and boundary
    cases. Hold the same physical input fixed on both sides.
  • For partial, stochastic or nondeterministic results, encode every
    observable distinction. A relation can have zero, one or many rows at
    an input. Preserve required joint outputs in a single tuple.
  • Include observable statuses such as unknown, unavailable, rejected
    and a legitimate zero. A numeric zero cannot represent all four.
  • When probabilities matter, compare the probability law or measure,
    including the joint distribution and normalization. Equal sets of
    possible outcomes do not imply equal probabilities. Bags, costs, order,
    timing and multiplicities need explicit representation if observable.
  • For changed coordinates or units, provide the map and its coverage
    and inverse proofs on the stated domain. A projection that merges two
    distinguishable original inputs changes the problem.
  • For a specification with free parameters, equality at one calibration
    is insufficient. Put each parameter in I or quantify over the entire
    allowed family. For coupled parameters, use a common admissible family.
  • For project physics, the reviewed numerical specification and its pinned
    formal imports control the inputs. Include each full joint 16D state,
    applicable return and measure conditions and the specified readout.
    A diagram, prose assertion or convenient fixture cannot fix an unknown.

An expansion may expose internal state w. SemanticAudit.project has semantics

  D_E(i)   iff there exists w with valid(i,w)
  G_E(i,o) iff there exists w with valid(i,w) and row(i,w,o).

The same w must satisfy the guard and the row. Only hide an auxiliary value
if the public specification permits it. If a witness must be shared across
several outputs, quantify it once over the joint output. If one choice must
work for every input, an independent existential witness per input would
weaken that requirement. Include the shared choice in the model or objective
and prove the right quantifier order.

In the worked example n is a positive one-based public index and y = n+1.
The expanded model stores an internal k with n = k+1 and y = k+2. Every
positive n admits such a k and every such k yields a positive n. The row
proof uses exactly that same k. The two representations have different
definitions. They agree at every public pair.


05   HOW A SEMANTIC CERTIFICATE SOLVES THE ORIGINAL QUESTION

A model contains domain, graph and a proof that its graph is supported on
its domain. A single reviewed objective P takes a model and returns a
proposition. It may quantify over all rows, require existence or express
properties of the whole relation. The two frozen requests have these shapes.

  def question   : Prop := objective compact
  def obligation : Prop := Certified compact expanded objective

Certified C E P requires four things.

  1. An actual existence proof that D_C is inhabited.
  2. A proof that P fails for at least one model.
  3. Same C E, covering every input and every observable pair.
  4. A proof of P E, the requested objective applied to the expansion.

The first condition prevents an empty domain from passing this operational
gate vacuously. It is an obligation on the submitter. A legitimately empty
domain can still satisfy Same. Treat that case under a separate reviewed
theorem and the standard check command. Nonempty admission alone says
nothing about the existence of an output for every input. Put totality in
P when it is required.

The second condition rejects a question that has nothing to do with the
model. Such a question has one answer for all models. If P E holds, then P
holds for every model and no counterexample exists. The spelling of P makes
no difference. SemanticAudit.constant_rejected proves this in general and
SemanticCases.cannotCertifyInNameOnly shows it for a question that hands its
model to a helper which drops it. The failing model can be very simple. The
example uses one that admits every input and answers none.

Same.equal uses function and propositional extensionality to obtain equality
of the models. Proof irrelevance identifies the two proofs of support.
SemanticAudit.recover transports P E along that equality to obtain P C.
The final theorem takes no new premise.

  theorem certificate : Certified compact expanded objective := ...
  theorem answer : objective compact := SemanticAudit.recover certificate

The CLI checks the final proof term itself. Proof irrelevance means that
two proofs of a single proposition can be definitionally equal even if one
uses an entirely different dependency. The return check therefore compares
the actual constant and arguments in the expression. A separate theorem of
the right type merely sitting in the same file earns no credit.

The narrow interface is intentional. Use closed named definitions without
universe parameters for the two models and the objective at the CLI boundary.
Use a named objective with an explicit model binder. Keep both model names
distinct. Give the two theorem declarations exactly the displayed types.
Use the direct application above for the final proof. Tactic-generated
wrappers and aliases may require a small explicit adapter. Preserve the
original theorem and audit the adapter separately.

The request is independently locked at both ends. The compact proof uses
the original claim. The certificate binds the reviewed expansion. Both are
checked in one loaded Lean environment. The semantic command always invokes
strict policy on each theorem, checks both frozen source definitions again,
and audits the transitive axioms of both targets. A binder, added guard,
one-way inclusion or a different final application cannot serve as the
requested certificate. The ordinary typeMatches field keeps its original
meaning of kernel definitional equality.

The binding check also rejects an objective whose outer binder is unused,
and two models that Lean finds equal by definition. This catches a second
name, a copied body and a rebuilt structure. It also blocks an expansion
that Lean can evaluate to the compact model. Use check for those. The
comparison has a fixed limit on effort. If it runs out, the report says so
under binding.expansion and notChecked.

A copy can still be padded or hidden so that Lean does not see the equality.
No program can rule this out. A certified pair is always equal, whether the
expansion adds something or not. The report asks the reviewer to judge it
and says when the expansion is built from the compact model itself.

A project may carry its own copy of SemanticAudit.lean. The command compares
every declaration in it with this release, apart from the proofs. An older
or edited file gives SEMANTIC_LIBRARY.

A reviewer must still reject an irrelevant toy model, a question that
depends on the model without asking what was meant, and models that both
omit the same case. No program can settle these, because the original
question exists only outside Lean. Boundary tests help with the last one.
Take the inputs from the original question, freeze them with --probe and
read the printed values.

For a chain C0, C1, ..., Cn, give each claimed equivalence its own reviewed
comparison. Use Same.trans to compose adjacent results. A single endpoint
certificate cannot establish that every intermediate transformation was
advertised correctly. Distinguish the first unproved transition from the
last proved one. For each actual use retain the caller, premise discharge,
substitution, domain and source location.


06   HOW TO READ A SEMANTIC REPORT

  lean-audit semantic MODULE FINAL QUESTION_FILE CERTIFICATE_FILE [options]

The two files come from freeze. Their source and target names supply the
four declarations. The command takes --scope, --allow-external, --json
and --limit. --strict is implicit. Do not mix in --expect, --contract,
--quality or --focus. Use the ordinary check command on the corresponding
target for a separate design review, quality policy or detailed focus.

  status                    NO_FLAGS or BLOCK for the entire command
  binding.code              BOUND or an unsupported or mismatched form
  binding.requiredScope     declarations that must be visible for a match
  missingScope              any of these declarations absent from scope
  questionSourceMatched     original compact definition matches its lock
  bridgeSourceMatched       original bridge definition matches its lock
  binding.expansion         not equal by definition, or undecided
  notChecked                what this report leaves to the reviewer
  answer                    complete strict report for the final theorem
  certificate               complete strict report for the bridge theorem

Read both subreports. A BOUND label only says the link has the required
shape. A custom axiom still blocks it. A positive command result requires
the entire set of checks to agree.

  SEMANTIC_SHAPE         expected a direct Certified application
  SEMANTIC_LIBRARY       another version of SemanticAudit.lean is loaded
  SEMANTIC_BINDING       missing named, closed model or objective definition
  SEMANTIC_IDENTITY      compact and expanded are the same by definition
  SEMANTIC_OBJECTIVE     unsupported or ignored model argument
  SEMANTIC_QUESTION      question or result differs from objective compact
  SEMANTIC_CERTIFICATE   certificate has a different statement
  SEMANTIC_RETURN        final proof is not a direct recovery term
  SEMANTIC_LINK          different certificate or model arguments

A blocked protocol does not imply a false theorem. The test named
SemanticCases.independent proves the requested compact answer without using
the certificate. This is a valid mathematical proof. It cannot certify that
the reported expansion was used. Failure to produce a bridge leaves an open
review obligation. An explicit Difference witness is stronger evidence.
It refutes the asserted equality.

The command checks an audited representation of the expansion. If an
external program, another Lean function or a numerical table is claimed to
implement it, bind the model to that implementation and prove the alignment.
A certificate about a convenient surrogate cannot verify unconnected code.


07   CHECK YOUR PROJECT

In the project being reviewed, rebuild the exact revision and its imports.
Use the same Lean version as the audit tool. Replace AUDITOR with the
absolute path to .lake/build/bin/lean-audit in the detector checkout
(lean-audit.exe on Windows). Replace Project.Proof with a module name,
and Project.result with the fully qualified theorem name.

  lake build Project.Proof
  lake env AUDITOR check Project.Proof Project.result --scope Project

By default the graph follows declarations in the named module and its
imported submodules. Each --scope adds an imported module prefix. Choose
one covering your definitions and local lemmas. Prefixes describe module
names, independent of declaration namespaces. Outside these prefixes,
the graph stops at the first reference. Lean still supplies transitive
axiom dependencies. Audit the source revision and pin external dependencies.
Use the target project's environment even when the tool is elsewhere.

08   CHECK THE ORIGINAL CLAIM

Write a separate reviewed Lean definition in the import closure, for example

  def requested : Prop := ∀ s : Nat, s ≤ boosted s

Pass its full name with --expect. Lean's kernel compares the theorem's
type with this closed proposition by definitional equality. A changed
domain, new hypothesis or weaker conclusion can fail here. Two logically
equivalent formulations may require a separate bridge proof. Check that
bridge as another theorem. A match still permits extra axioms.

For comparisons between revisions or checkouts, freeze the reviewed claim
before accepting proof edits. Use a fresh filename.

  lake exe lean-audit freeze AuditCases AuditCases.requested claim.json --as AuditCases.derived --question "Does the count cover every signal?"
  lake exe lean-audit check AuditCases AuditCases.derived --contract claim.json --expect AuditCases.requested --strict

You can also freeze an already reviewed theorem. Its name defaults to the
target. Use --as to bind the contract to a different candidate name.
Review the generated file and protect it from the proof author. Use the
same scope for subsequent checks. Never regenerate it to clear a failure.
A baseline copied from the submission can preserve the very mistake you
are trying to detect.

The contract compares printed statements, SHA-256 expression fingerprints,
local definitions and constructor signatures under the statement, and
names at the scope boundary. Proofs of helper theorems can change. The optional
reviewer policy lives in two arrays in the contract. For example

  "required": ["AuditCases.liftSignal"],
  "forbidden": ["AuditCases.factoryClaim"]

These names refer to the observed graph, including the target, external
boundary and transitive axioms. A forbidden helper hidden beyond the
boundary can escape detection. Expand --scope where necessary. A required
reference is evidence of occurrence only. It can be redundant.

09   FOLLOW ONLY THE RELEVANT PATHS

  lake exe lean-audit check AuditCases AuditCases.viaDefinition --focus AuditCases.InBand
  lake exe lean-audit check AuditCases AuditCases.derived --focus AuditCases.boosted --focus AuditCases.factoryClaim
  lake exe lean-audit check AuditCases AuditCases.derived --json > audit.report.json
  lake exe lean-audit export AuditCases > audit.graph.json

Start with the short text report. --limit N bounds displayed errors and
warnings. Use --focus for a definition, theorem, structure or instance.
It shows the role, a shortest path, a source location where available and
a preview. Repeat it to compare relevant and inactive declarations.

Parse --json locally. Send the reviewer only the statement, failed checks,
shortest paths and the evidence needed to judge each. The full graph can
include private definitions. Keep reports and exports local by default.

  status            BLOCK, REVIEW or NO_FLAGS
  contract          matched, failed or unchecked
  probes            reviewed and observed Boolean tests
  externalModules   compiled owners of boundary declarations
  reviewExternal    external paths specific to the reviewed claim and probes
  typeMatches       true, false or null if --expect was omitted
  findings          code, severity, declaration, module, line, path,
                    message and evidence. Line 0 means unavailable.
  binders           parameters, types, proposition and use information
  active, inactive  local declarations reached or missed from this target
  generatedInactive compiler helpers outside the path
  typeReachable     first edge starts in the target type
  valueReachable    first edge starts in the whole proof value
  bodyReachable     first edge starts after matching outer lambdas
  parents           one shortest path tree with edge types
  external, axioms  boundary references and transitive trust assumptions

After the first edge, paths can include types, values and constructor
signatures. These lists can overlap. Inspect the evidence before attributing
a role to a declaration. Unused infrastructure may support other targets.
An eta-short proof can hide parameter use. Binder occurrences in proof terms
can be redundant.

  Exit 0   No blocking finding. REVIEW still needs a human decision.
  Exit 1   An error or a warning under --strict. Inspect stdout.
  Exit 2   Invalid request, configuration or runtime failure. Inspect stderr.
  Other    Treat a crash, timeout or missing output as an incomplete audit.

SORRY and CUSTOM_AXIOM block. The default trust policy allows propext,
Classical.choice and Quot.sound. The report lists them when present.
A contract can forbid them. Warnings flag supplied conclusions, definition
and field matches, and unused hypotheses. OPTION_IN_DEFINITION flags a
local definition under the statement that references just one of the two
Option constructors. The choice may be legitimate or occur in a branch.
Inspect the definition with --focus. Printed-pattern checks can miss
or overstate similarities. An independent reviewer decides if a premise
is legitimate. NO_FLAGS with no reviewed claim leaves the objective open.

Report the gap

Quote the original claim and the Lean statement. Identify any changed
domain, new premise or definition that decides the result. Show the
shortest concrete path. Try a boundary case or remove the disputed input
in a disposable copy and rebuild. Record exactly what failed or survived.
The executable does not edit proofs or invent counterexamples.

Contracts lock SHA-256 fingerprints of whole expressions. They ignore the
names of bound variables. The contract also compares the printed text, so a
new notation or a renamed bound variable can block an honest submission.
Read both versions before deciding.

Contracts written before 0.4.0 hold 32-bit hashes. Two different definitions
with one such hash can be found together in seconds, and one that matches a
fixed definition takes about four billion tries. These contracts raise
WEAK_FINGERPRINT, which blocks strict review.

Two different Lean names can print alike. Reports and contracts then add a
fingerprint in square brackets to the name that would not read back as
itself. Names made by macros carry one as well.

The kernel comparisons have no time limit. A claim that is slow to compute
can keep the program running. Stop it and state the claim in another form.
A stopped run is no result.

Use --expect alongside reviewed definitions, a pinned revision and a
protected contract. The audit reads compiled artifacts and trusts the build.
It cannot infer intent or decide whether a formalization captures the
real-world question.


10   HOW THE OTHER CHECKS WORK

Claims, definitions and scope

  A theorem can keep the same printed name while a predicate underneath
  it changes. Contract.lean walks the statement's local dependencies,
  recording the type, defining expression fingerprint, constructors,
  fields and boundary references. For theorem dependencies it locks the
  statement, leaving room for a different proof of that same statement.
  It does not indiscriminately freeze all helper proof bodies.

  Strict review requires a separately supplied expectation or a contract.
  Use both for ordinary acceptance. For a semantic run, each frozen file
  supplies its own source name. A strict check follows the boundary of the
  reviewed proposition and its probes as well as the target. Choose scopes
  by module prefix, including the modules defining the claim and models.
  A namespace alone need not identify the compiled module.

  The default strict trust boundary covers Init modules resolved under the
  pinned toolchain. Every other module needs inspection through --scope or
  an explicit --allow-external PREFIX decision. Names alone cannot verify
  a dependency. Pin and independently review everything beyond the chosen
  boundary. Never grant a blanket exception just to obtain a green run.

Boundary probes

  Put small closed Boolean definitions next to the independent claim.
  Add --probe NAME to freeze for each positive and negative control.
  Use definitions that reduce to true or false by kernel computation.
  The probe's expression and result are compared independently. A changed
  test, changed observed value or unavailable test can block acceptance.
  A probe locks its own expression and result, and not the helpers it
  calls. The statement's own definitions are locked separately.
  See domain_control.py for two versions of the same imported predicate.

  Contracts are written in schema 3. Schemas 1 and 2 are older and hold
  32-bit hashes. Freeze the reviewed source again to replace them. Probes are
  diagnostic witnesses, separate from proof dependencies. The release
  tests include definition drift, missing imports, a lost boundary input,
  a newly admitted input and an edited test. Matching a finite set of
  examples does not imply universal equivalence.

Assumptions, proof terms and axioms

  The exporter reads expression references before pretty-printing. A
  hidden condition may enter through an implicit argument, instance,
  constructor, field, definition or imported lemma. The shortest path
  helps locate it. Reachability means an expression references something.
  It does not prove that the step is necessary or sufficient.

  The tool flags a used assumption with the shape of the goal, a field or
  definition that supplies a conclusion, and selected ignored propositional
  assumptions. Printed-pattern matches are heuristics. An independently
  justified interface can legitimately contain what a caller needs.
  Verify how the caller obtained the value and all of its hypotheses.

  SORRY and CUSTOM_AXIOM block acceptance. The default policy admits
  propext, Quot.sound and Classical.choice. A reviewer can forbid any of
  these in a contract. Inspect the complete axiom list for each target.
  A certificate existing as a name or review root is insufficient. The
  semantic command obtains its transitive axioms separately, including
  assumptions behind an external dependency.

Trivial and conflicting conditions

  EMPTY_DOMAIN recognizes selected reducible empty binder types.
  CONTRADICTORY_GUARDS looks for a premise and its direct negation.
  TRIVIAL_CONCLUSION looks for reducible truth and elementary reflexive
  equalities or equivalences. Predicate checks try fresh arbitrary
  arguments to detect definitions that always reduce to true, false or a
  reflexive comparison. OPTION_IN_DEFINITION highlights a definition that
  mentions only one Option constructor. These findings deserve inspection.
  Hard contradictions and vacuity can survive these syntactic checks.

Generality and proof design

  The optional --quality FILE compares a single target against a separate
  plan. See chain-review/README.md for the full schema. Supply all three
  controls together for an ordinary acceptance run.

  lake exe lean-audit check AuditCases AuditCases.derived --expect AuditCases.requested --contract claim.json --quality chain-review/example.json --strict --json

  Schema 2 can inventory allowed definitions in addition to helpers,
  intentional facades and the modules to inspect. Check the two targets
  separately when reviewing the design of a semantic submission. Use each
  target's own --expect, --contract, --quality and --scope choices.

  A proposed new premise and an open obligation answer different questions.
  The first asks what extra condition entered. The second asks what the
  original problem still needs. They can occur together. A fixed test input
  may also leave a gap without introducing a new premise. Inspect the
  generality decision, unused plan entries, proposed specializations and
  scope changes. Repeated statements and forwarding helpers are leads for
  review. They cannot decide mathematical elegance or necessity.

Published explanations

  The optional prose-review tools run separately. They compare an article
  with its plan and an independent reading. Their seven criteria cover the
  argument, purpose, understanding, drift, efficiency, transfer and deletion.
  A grade cannot verify a Lean theorem. Static extraction also cannot check
  the meaning of a figure or everything a browser displays.

  On a specification project, work from the original requirements to the
  checked declarations and back from the displayed argument to its sources.
  Record every real use of a shared helper separately. Keep the first
  missing implication visible. Recheck downstream callers after a change.

  The name T24 comes from the physics project that uses this method. Its
  specifications face five numbered tests. T20 removes load-bearing prose,
  T21 checks coverage against an independent inventory, T22 checks the Lean
  chains and T23 checks derivation correspondence. T24 contributes formal
  equivalence evidence. This executable does not run the other four.


11   REPRODUCTION AND REGRESSION TESTS

From the repository root, use the pinned toolchain. Python uses the standard
library for the following tests.

  lake build lean-audit AuditCases SemanticCases SemanticLaws
  lake env lean CheckSemantic.lean
  lake env python test_semantic.py -v
  lake env python test_fingerprint.py -v
  lake env python test_cli.py -v
  lake env python domain_control.py
  lake env python release_examples.py
  python -B -m unittest discover -s prose-review

The axiom commands identify the trust assumptions of each listed proof.
The example certificate is axiom-free. The example final answer and recover
use propext and Quot.sound. The optional classical no-difference converse
also uses Classical.choice. It is separate from recover.

test_fingerprint.py compares the SHA-256 code with Python's hashlib. It also
builds two rules that print alike and share a 32-bit hash. One admits the
input that refutes the claim and the other drops it. The check must block.
A second pair keeps the reviewed rule in place under a name that prints the
same, while the proof uses another rule from outside the scope.

test_semantic.py constructs disposable negative controls. These include a
proof from an external axiom and a placeholder. Neither belongs to the
library or to the reviewed claims. The tests require both theorem reports
to detect them. Further controls change a frozen definition, replace a
two-way proof with one implication, add a guard, remove module coverage,
cross-credit a helper, bypass the certificate and substitute a different
proof of precisely the same type.

A portable project layout keeps the reviewer-controlled model definitions,
objective and request together, and the implementation in another module.
For an external project, include the reviewed SemanticAudit.lean module
under that module name. Use the same toolchain for the auditor and the
project. Freeze in the reviewer environment, then invoke the auditor under
the implementation project's lake env. Protect the original version of
SemanticAudit.lean against substitution along with the model definitions.

  lake env AUDITOR freeze Project.Claims Project.question Q.json --as Project.answer --scope SemanticAudit
  lake env AUDITOR freeze Project.Claims Project.obligation B.json --as Project.certificate --scope SemanticAudit
  lake env AUDITOR semantic Project.Solution Project.answer Q.json B.json --scope Project.Claims --scope SemanticAudit --json

Here AUDITOR is an absolute executable path. Expand --scope to all local
dependencies as required. Add the same model imports to each freeze that
will appear in the corresponding statement during review. Preserve the
reviewed source revision even if the implementation uses another checkout.


12   REVIEW RECORD TO KEEP

  Original question, exact independent proposition and intended scope
  Common input type, output type and observable failure states
  Compact and expanded declarations with module and commit
  Projection, witness scope, boundary rules and permitted assumptions
  Objective and evidence it captures the original question
  Candidate, certificate and exact return term
  Frozen contract pair and reviewer identity
  Toolchain, package revisions, build log and trusted boundaries
  Both strict reports, axiom lists and any quality plans
  Positive and negative probes with observed results
  Counterexample or first unproved implication on each affected path
  Decision, reviewer, affected callers and reason to reopen

Record three different outcomes. A verified counterexample refutes the
particular correspondence. Missing evidence leaves it unresolved. A clean
comparison establishes the stated obligations only under the reviewed
definitions and trusted build. Keep all three distinct when reporting an
audit publicly.

For implementation details see SemanticAudit.lean, SemanticLaws.lean,
SemanticReview.lean, Fingerprint.lean, Extractor.lean, Audit.lean,
Contract.lean, Quality.lean and Main.lean. SemanticClaims.lean supplies the
worked requests. SemanticCases.lean supplies the proofs and mathematical
counterexamples.
RELEASE_NOTES.md describes this release and the earlier detector controls.
