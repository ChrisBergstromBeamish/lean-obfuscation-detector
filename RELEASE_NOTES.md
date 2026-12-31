# Lean Obfuscation Detector 0.4.0

31 December 2026 · [Project](https://github.com/ChrisBergstromBeamish/lean-obfuscation-detector) · [0.3.0 notes](#lean-obfuscation-detector-030)

**A reviewed definition could be swapped without a flag in 0.3.0 and earlier. Upgrade, and freeze every contract again.** We found two ways to do it while closing the gaps listed in the 0.3.0 notes. Version 0.4.0 blocks both. It also blocks both listed tricks as they were written, and it says openly what it leaves to the reviewer.

## Two ways to swap a definition

In both cases a rule decides which numbers are allowed, and the claim is about every allowed number. The reviewed claim is false. The submission proves it for a stricter rule. We checked it with `--strict`, `--expect` and a contract frozen from the reviewed rule.

| Swap | Why 0.3.0 missed it | 0.3.0 | 0.4.0 |
|---|---|---|---|
| A hidden setting is 190205 in place of 116525 | Both rules print the same text and have the same 32-bit hash | **`NO_FLAGS`** | `BLOCK`, `DEFINITION_CHANGED` |
| The reviewed rule stays in place under a name that prints the same, and the proof uses another rule from outside the scope | Names were compared as printed text | **`NO_FLAGS`** | `BLOCK`, `DEFINITION_MISSING` |

**The hash.** A plain search found the two numbers in seconds. Matching a definition that someone else has already fixed takes about four billion tries by the same method. That is within reach of an ordinary computer. Contracts now hold SHA-256 fingerprints.

**The name.** This affects names written with `« »`, private helpers in a module whose file name needs those marks, and helpers defined by a macro. We found no way to do it to a plain name such as `Rules.Eligible`. Two different names now always have two different texts in contracts and reports.

`test_fingerprint.py` builds both swaps, proves in Lean that the reviewed claim is false, and requires the block.

## The two tricks from the 0.3.0 notes

| Attempt | 0.3.0 | 0.4.0 |
|---|---|---|
| The question ignores its model through a helper definition | `NO_FLAGS` | No certificate exists |
| The "expansion" is a second name for the compact model | `NO_FLAGS` | `BLOCK`, `SEMANTIC_IDENTITY` |
| The same second name, padded or hidden so that Lean cannot see it | `NO_FLAGS` | `NO_FLAGS`, with an open question in the report |

**A question must be able to fail.** The certificate now includes a model for which the question is false. A question that ignores its model has one answer for all models, so it cannot have both that counterexample and a proof. `SemanticAudit.constant_rejected` proves this for every spelling of such a question.

**An expansion that Lean finds equal to the original is refused.** This catches a second name, a copied body and a rebuilt structure. It cannot catch every copy, because a certified pair is always equal. Every report therefore asks the reviewer whether the expansion adds anything, and says when it is built from the original model itself. No false answer gets through this way.

**A project must carry the current `SemanticAudit.lean`.** The program compares the loaded file with its own. An older or edited copy gives `SEMANTIC_LIBRARY`.

## What still needs a reviewer

No program can settle the first two, because the original question exists only outside Lean. Every `semantic` report now ends by listing them.

- **Does the Lean question ask what was meant?** A question can depend on its model and still be the wrong question.
- **Is a case missing from both models?** Then the models agree and the command sees no difference.
- **Does the expansion add anything?** Lean cannot tell a faithful expansion from a disguised copy.

Boundary tests help with the second. Take an input from the original question, name it with `--probe`, and `freeze` prints whether the model admits it.

```sh
lake exe lean-audit freeze SemanticClaims SemanticClaims.question question.json --as SemanticCases.answer --scope SemanticAudit --probe SemanticClaims.admitsOne --probe SemanticClaims.admitsZero
```

## Test results

| Run | Observed result |
|---|---|
| 0.4.0, Lean 4.37.0-rc1 | All 19 detector tests, 18 semantic tests, 6 fingerprint tests and 38 `prose-review` tests passed. Both demonstration programs produced the expected outcomes. |
| 0.4.0, Lean 4.38.0-rc2 | The same tests passed. Both demonstration programs produced the expected outcomes. |

A reviewer that took no part in the work, a separate Claude agent, attacked two drafts of this release. It found the name swap, the missing check of `SemanticAudit.lean` and a gap in the first version of that check. All three are fixed, and the tests include them.

The example certificate and `constant_rejected` use no axioms. The final answer uses `propext` and `Quot.sound`. These examples were chosen to exercise specific behaviors and cannot estimate a detection rate on unseen proofs.

## Upgrade

- **Freeze every contract again from the reviewed source.** An older contract still runs, but it raises `WEAK_FINGERPRINT`. That gives `REVIEW`, or `BLOCK` with `--strict`. The `semantic` command refuses it.
- **Add one proof to each 0.3.0 certificate.** The new field is `refutable : ∃ m, ¬ objective m`. [SemanticCases.lean](SemanticCases.lean) has a short example.
- `check`, `export` and `--quality` otherwise behave as they did in 0.3.0.
- **Replace `SemanticAudit.lean`** in any project that carries its own copy.
- A changed proof of an instance no longer blocks a contract. Printed text is still compared, so a new notation or a renamed bound variable can block an honest submission.
- The program has no time limit. A claim that is slow to compute can keep it running, as in 0.3.0. A stopped run is no result.
- Use the same Lean version for the detector and the project, and isolate unfamiliar builds. The detector does not sandbox them.

# Lean Obfuscation Detector 0.3.0

31 December 2026 · [Project](https://github.com/ChrisBergstromBeamish/lean-obfuscation-detector) · [0.2.0 notes](#lean-obfuscation-detector-020)

**Two claims can both be true while one of them has quietly lost an input.** A proof that they are equivalent then says nothing about the loss. Version 0.3.0 adds a `semantic` command that compares the inputs and the answers themselves, one by one, before it accepts an expanded version of a problem.

## The case that prompted the release

A table has a row for every positive number n, and the row holds n + 1. We ask whether every row holds a value above n. A second table answers the same question but starts at 2.

| Observation | Original table | Changed table |
|---|---|---|
| Allowed inputs | 1, 2, 3, … | 2, 3, 4, … |
| Is every value above its input? | Yes | Yes |
| Has a row for input 1? | Yes | **No** |

Both answers are yes, so Lean proves that the two claims are equivalent (`SemanticCases.bothTrue`). We gave that proof to both versions, with the equivalence itself as the reviewed claim.

| Audit | Observed verdict | Why |
|---|---|---|
| 0.2.0, strict `check` | `NO_FLAGS` | The proof does establish the stated equivalence |
| 0.3.0, strict `check` | `NO_FLAGS` | Ordinary checks have not changed |
| 0.3.0, `semantic` | `BLOCK`, `SEMANTIC_SHAPE` | An equivalence of finished claims is not accepted as a bridge |

The bridge that `semantic` does accept cannot be proved for the changed table. `SemanticCases.removedInput` names input 1 as the difference, and `SemanticCases.cannotCertifyNarrow` proves that no certificate exists.

## What the new command requires

The reviewer writes a compact model of the problem, the expanded model and the question, then freezes two requests before seeing a solution. The command passes only if all of these hold.

- Every allowed input and every input–output pair is preserved in both directions.
- At least one input is allowed.
- The question is proved for the expanded model.
- The final theorem is a direct application of that exact certificate. A correct proof that bypasses it is blocked.
- Both theorems pass strict review separately, including their axioms.

```sh
lake build lean-audit AuditCases SemanticCases SemanticLaws
lake exe lean-audit freeze SemanticClaims SemanticClaims.question question.json --as SemanticCases.answer --scope SemanticAudit
lake exe lean-audit freeze SemanticClaims SemanticClaims.obligation bridge.json --as SemanticCases.certificate --scope SemanticAudit
lake exe lean-audit semantic SemanticCases SemanticCases.answer question.json bridge.json --scope SemanticClaims --scope SemanticAudit
```

[SemanticCases.lean](SemanticCases.lean) also proves two other traps. Two tables can have the same set of answers with the answers swapped between inputs. Two tables can have identical rows while one admits an extra input that has no answer. [The technical guide](readme.txt) gives the mathematics, the failure codes and the review steps.

## Attempts to get past it

| Attempt | Result |
|---|---|
| A submission ships its own weakened `SemanticAudit` module | `BLOCK`, `DEFINITION_CHANGED` |
| The certificate is proved with `native_decide` | `BLOCK`, `CUSTOM_AXIOM` |
| The certificate rests on an imported axiom or on `sorry` | `BLOCK`, `CUSTOM_AXIOM` or `SORRY` |
| The answer gains an extra hypothesis | `BLOCK`, `SEMANTIC_QUESTION` |
| The answer uses a different proof of the same certificate | `BLOCK`, `SEMANTIC_LINK` |
| The question ignores its model through a helper definition | **`NO_FLAGS`** |
| The "expansion" is a second name for the compact model | **`NO_FLAGS`** |

The last two get through. Both are written into the frozen request, so the reviewer has to catch them before freezing it. If both models omit the same case, the command cannot see that either.

## Test results

| Run | Observed result |
|---|---|
| 0.3.0, Lean 4.37.0-rc1 | All 19 detector tests, 13 semantic tests and 38 `prose-review` tests passed. Both demonstration programs produced the expected outcomes. |
| 0.3.0, Lean 4.38.0-rc2 | All 19 detector tests and 13 semantic tests passed. Both demonstration programs produced the expected outcomes. |

The example certificate uses no axioms. The final answer uses `propext` and `Quot.sound`. These examples were chosen to exercise specific behaviors and cannot estimate a detection rate on unseen proofs.

## Upgrade

- `check`, `freeze`, `export`, `--strict` and `--quality` behave as they did in 0.2.0. A contract frozen by 0.2.0 still works.
- `semantic` is optional. It always runs in strict mode and accepts one form of final proof. Other valid proofs may need a short adapter.
- Use the same Lean version for the detector and the project, and isolate unfamiliar builds. The detector does not sandbox them.

# Lean Obfuscation Detector 0.2.0

24 December 2026 · Local release candidate · [Project](https://github.com/ChrisBergstromBeamish/lean-obfuscation-detector) · [Public comparison revision](https://github.com/ChrisBergstromBeamish/lean-obfuscation-detector/tree/2e3da3a3e739e72071219f49cb0829fb7aa2755f)

**The old detector accepted a proof after the failing input disappeared.** Lean checked the arithmetic correctly. The definition of “eligible” had changed in a separate module. The text of the theorem stayed the same. Version 0.2.0 can point to the module, the changed definition and a specific input the theorem no longer covers.

## The case that prompted the release

We asked whether every eligible natural number is at most 2. A reviewer froze the question. A second build changed only the imported eligibility rule before supplying the proof.

| Observation | Reviewed rule | Submitted rule |
|---|---|---|
| Eligible numbers | 0, 1, 2, 3 | 0, 1 |
| Does 1 qualify? | Yes | Yes |
| Does 3 qualify? | Yes | No |
| Does the bound hold? | No. 3 exceeds 2. | Yes. Every remaining number is at most 1. |

Lean checked the original counterexample with `#guard` and compiled the submitted theorem. In every detector run on the submission, the candidate matched the expected Lean type and used no axioms. Both sides of the comparison saw the submitted rule. That is why an independently preserved reference matters.

| Audit configuration | Observed verdict | Evidence |
|---|---|---|
| 0.1.0, strict, expected claim, frozen contract and quality plan, imported rule omitted | `NO_FLAGS` | Contract matched |
| 0.2.0, exploratory, same incomplete coverage | `NO_FLAGS` | Exploratory mode still permits incomplete coverage |
| 0.2.0, strict, same incomplete coverage | `BLOCK` | `UNREVIEWED_MODULE` on `answer → Eligible` |
| 0.2.0, rule included when freezing and checking | `BLOCK` | `DEFINITION_CHANGED` on `answer → Eligible` |
| 0.2.0, external rule explicitly trusted, two frozen tests | `BLOCK` | `PROBE_RESULT_CHANGED` for 3. The test for 1 stayed true. |

The definition comparison already existed. The upgrade makes omitted coverage visible and adds evidence of how a change affects individual inputs.

## Eight gaps, the misleading claims they allow, and the checks we added

These are gaps reproduced in our detector or its review process. We did not benchmark competing projects for these failures. All examples below use small mathematical propositions. Each **pseudocode** block illustrates the misleading move. Each **toy test** names executable fixtures and the findings they produced.

`BLOCK` stops acceptance. `REVIEW` calls for interpretation and also blocks under `--strict`. `NO_FLAGS` means the enabled checks produced no actionable finding. A review warning alone establishes neither a mathematical error nor intent to mislead.

### 1. A strict audit could run without the requested claim

**Risk.** A proof about a small range can be described as a proof about every input. A reviewer who runs strict mode alone may never compare the two.

**Pseudocode**

```text
request  for every n, n ≤ clipped(n)
submit   for every n ≤ 1, n ≤ clipped(n)
run      strict check without the request
```

**Change.** Strict checks require an expected proposition or a frozen contract. A missing comparison produces `CLAIM_UNCHECKED`. Supplying an independently written claim remains the reviewer's responsibility.

**Toy test.** `AuditCases.narrowed` caps a reading at 1. Input 2 refutes the unrestricted claim. The old strict invocation returned `NO_FLAGS`. The new one blocks without a claim. Supplying `--expect AuditCases.unrestricted` exposes `TYPE_MISMATCH`. The quality review also reports the extra premise and open obligation.

### 2. A definition could sit outside the reviewed modules

**Risk.** A prover can preserve the visible statement while changing a definition reached through an import. Even checking only the proof's dependencies can miss a definition used solely by the reviewer's claim.

**Pseudocode**

```text
freeze   ∀ n, Eligible(n) → n ≤ 2       with Rules omitted
replace  Rules.Eligible(n) = (n ≤ 3)   with (n ≤ 1)
prove    the unchanged statement using the smaller bound
```

**Change.** Strict checks follow the claim, proof and selected tests to their compiled module boundaries. They identify the owning module even when a declaration's namespace suggests another origin. Only toolchain `Init` modules receive implicit trust. Include local modules with `--scope` when freezing and checking. Use `--allow-external` only for dependencies verified separately.

**Toy test.** In `domain_control.py`, the missing module is `Rules`. The incomplete audit now blocks. Including it exposes the changed body. In `test_claim_only_dependency`, the proof spells out `n ≤ 1` directly. The detector still finds the path `wanted → Eligible`. In `test_boundary_uses_module_not_namespace`, the declaration `Init.borrowed` belongs to `InitOther` and requires review.

### 3. A trusted external rule could silently change which examples qualify

**Risk.** A trusted module prefix says where inspection stops. It cannot preserve the behavior of a definition behind that boundary. A replacement test could also conceal a lost case.

**Pseudocode**

```text
review   accepts(1) = true and accepts(3) = true
change   the external cutoff from 3 to 1
report   only the unchanged result for 1
variant  delete the test for 3 or replace a test by its old answer
```

**Change.** Freeze named, closed Boolean definitions with repeated `--probe` options. The kernel evaluates them on both revisions. The contract records the module, expression, Lean expression fingerprint and result. The JSON report pairs each reviewed observation with its current value. Changed results, altered expressions and missing or unevaluable tests block the check.

**Toy test.** `domain_control.py` deliberately trusts `Rules` to isolate this check. Input 3 changes from true to false and input 1 stays true. A second pair expands the bound from 0 to 1. Input 1 changes from false to true. Both runs report `PROBE_RESULT_CHANGED`. Replacing a previously false test with the constant false produces `PROBE_CHANGED` even though its answer is unchanged. Renaming it yields `PROBE_UNAVAILABLE`. The unchanged control passes.

**Limit.** The reviewer chooses the examples. Changes outside those examples can escape this check. Freeze the full local definition whenever possible.

### 4. A universal claim could have no eligible inputs

**Risk.** An impossible guard makes any conclusion follow. The same effect occurs when a variable has an empty type.

**Pseudocode**

```text
Eligible(n) := False
prove ∀ n, Eligible(n) → n = 0 by eliminating the impossible premise
```

**Change.** The detector reduces active predicates on arbitrary arguments. It also checks whether a target binder reduces to `False`, `Empty` or `PEmpty`.

**Toy test.** `AuditCases.emptyGuard` uses `noInputs n := False` to derive `n = 0`. It triggers `PREDICATE_ALWAYS_FALSE` and `EMPTY_DOMAIN`. `AuditCases.noMembers` quantifies directly over `Empty` and triggers `EMPTY_DOMAIN`. Both returned `NO_FLAGS` in 0.1.0.

### 5. Two individually plausible requirements could contradict each other

**Risk.** No input can satisfy a condition and its negation together. Neither condition is necessarily false on its own.

**Pseudocode**

```text
require P
require not P
derive False from the pair
use the contradiction to justify any requested result
```

**Change.** The target check compares direct premises in the same list of binders. It looks for a proposition and a negation whose argument is definitionally equal to that proposition. It makes no inference across separate branches of a disjunction.

**Toy test.** `AuditCases.conflicting` takes `hp : P` and `hn : ¬P` and returns `hn hp`. `conflictReverse` reverses their order. Both changed from `NO_FLAGS` to `CONTRADICTORY_GUARDS`. The legitimate negative statement `legit` remains clear. The check does not solve arbitrary systems of inequalities.

### 6. A certificate could certify every possible input

**Risk.** An explanation can credit a filtering condition that imposes no restriction. The rest of the theorem may still be correct.

**Pseudocode**

```text
passes(a, b, c) := True
alias := passes
bundle(n) := pair(proof of alias(n,n,n), independentProof(n))
submit second component of bundle(n)
describe the first component as a substantive test
```

**Change.** The kernel reduces active transparent predicates with fresh arguments, including aliases and abbreviated function types. The report shows whether the predicate was reached through the statement, the proof or both.

**Toy test.** `AuditCases.carried` and `derived` prove the same requested theorem. Both have empty axiom lists. Only `carried` reaches `gateAlias` and `allInputs` through the proof. The new strict check blocks it with `PREDICATE_ALWAYS_TRUE`. `derived` passes. The unused definition `notUsed` creates no warning. A dependency path alone cannot establish that a certificate is mathematically necessary.

### 7. A named predicate could compare a quantity with itself

**Risk.** A definition can look like a comparison of two independently computed values when the second expression simply returns the first.

**Pseudocode**

```text
matches(n) := n = identity(n)
prove ∀ n, matches(n) by reflexivity
```

**Change.** For an active predicate reducing to equality or equivalence, the kernel compares its two sides with arbitrary arguments. This detects identities hidden behind computation.

**Toy test.** `AuditCases.assigned` proves `sameValue n`, defined as `n = (fun x => x) n`. The previous result was `NO_FLAGS`. The new result is `REFLEXIVE_PREDICATE` on `sameValue`.

### 8. A meaningful relation could become trivial at the call site

**Risk.** A legitimate comparison between two values can be invoked twice on the same argument. The declaration of the comparison itself is unobjectionable.

**Pseudocode**

```text
relation(measured, predicted) := measured = predicted
submit relation(measured, measured)
variant  submit True as the conclusion
```

**Change.** The detector also examines the actual target after exposing its outer form. It flags `True` and equality or equivalence with identical operands. It deliberately avoids classifying every computable equality as a copy.

**Toy test.** `AuditCases.appliedTwice` proves `relation n n`. `AuditCases.automatic` proves `True`. Both changed from `NO_FLAGS` to `TRIVIAL_CONCLUSION`. A reviewer must decide whether the original task actually requested an identity.

## Tools and public work reviewed

We read the published documentation and available audit reports. We implemented the checks independently and ran our own detector. The table distinguishes features in this release from follow-up work.

| Project | Idea reviewed | Use in this release |
|---|---|---|
| [lean-proof-xray](https://github.com/altunsumerve/lean-proof-xray) | Carried assumptions, constant predicates and repeated statements | Follow active predicates and group repeated theorem statements for review. |
| [lean-tcb](https://github.com/OathTech/lean-tcb) | Definitions that determine the meaning of a claim | Record module owners and inspect the claim separately from the proof. |
| [axiom-audit](https://github.com/leanprover-community/axiom-audit) | Reuse axiom dependency work | Collect transitive axioms once for a single target. Full exports retain per-declaration lists. |
| [is-my-lean-proof-vacuous](https://github.com/LionSR/is-my-lean-proof-vacuous) | Unfolding and vacuous statements | Recognize simple empty domains and reflexive goals. |
| [atp-checkers](https://github.com/Shashi456/atp-checkers) | Contradictory guards and arithmetic pitfalls | Check direct contradictions. General cast and truncation checks remain open. |
| [Comparator](https://github.com/leanprover/comparator) | Independent challenge comparison | Require a comparison in strict mode. Independent replay remains separate. |
| [lean4export](https://github.com/leanprover/lean4export) | Export declarations for independent replay | Considered for future cross-checks. No replay integration shipped. |
| [Anchor](https://github.com/jonwashburn/anchor) | Consistency, necessity and removable assumptions | Separate observed dependencies from necessity. Certificate integration remains open. |
| [QED_LEAF](https://github.com/vaibhav-baj/QED_LEAF) | Build trust and adversarial controls | Exercise paired revisions and report the Lean version. Build attestation remains open. |
| [LeanScreen](https://github.com/ibrahimmian36/leanscreen) | Compare the prose with formal clauses | Tie tests to reviewer-selected examples. A human still checks the prose. |
| [formalization-assurance](https://github.com/math-commons/formalization-assurance) | Explain why definitions and assumptions are accepted | The companion workflow records why each test and external module was chosen. |
| [Alpoge-Anonymous-Claude](https://github.com/MichaelDevine/Alpoge-Anonymous-Claude) | Reversible helper-name maps | A future control can test whether renaming affects findings. |

**Related Riemann audit.** [Schiller's Appendix H](https://arxiv.org/pdf/2611.37492) describes an unconditional predicate in an intermediate construction. That motivated the certificate example. Our examples demonstrate detector behavior. We did not run this release over the full [Riemann repository](https://github.com/leanprover-community/riemann-hypothesis), establish an error in its proof or determine anyone's intent.

## Reproduce the results

Run these commands from the upgraded checkout with its pinned Lean toolchain. The two Python demonstrations compile or inspect local toy fixtures. They fail if the observed verdicts differ from the expected ones.

```sh
lake build lean-audit AuditCases
lake exe lean-audit --version
lake env python test_cli.py
lake env python release_examples.py --json-out examples.json
lake env python domain_control.py --json-out domains.json
```

For the 0.1.0 comparison, copy only `AuditCases.lean`, `release_examples.py` and `domain_control.py` into a separate clean 0.1.0 checkout. Build the old executable and fixtures there. Add `--baseline` to both demonstration commands. Keep reference files separate from submitted files.

| Run | Observed result |
|---|---|
| 0.1.0, Lean 4.37.0-rc1 | All 11 example invocations returned `NO_FLAGS`. The changed-domain strict test also passed. |
| 0.2.0, Lean 4.37.0-rc1 | All 19 detector tests passed. Of 11 example invocations, 2 blocked, 7 requested review and 2 controls passed. All 8 domain checks produced the expected outcomes. |
| 0.2.0, Lean 4.38.0-rc2 | All 19 detector tests and all 8 domain checks passed on the second toolchain. |
| Companion workflow, Lean 4.37.0-rc1 | All 15 completion tests passed with a temporary rebuilt catalog. They include a real Mathlib dependency, frozen examples and a changed approval policy. Four moved page references prevented use of the live catalog. |

These are regression examples chosen to exercise specific behaviors. They cannot estimate a detection rate on unseen proofs.

## Upgrade and interpretation

- **Strict review.** Use `--expect` or `--contract`. Prefer both with independently reviewed sources. Include local claim and test modules in scope. An incomplete exploratory scan can still return `NO_FLAGS`.
- **Compatibility.** Contracts without probes retain schema 1. Contracts with probes use schema 2 and require the new reader. Keep the toolchain and notation imports consistent. We observed `Nat` printed as `ℕ` after importing Mathlib only on the submission side. Since the contract compares text as well as an expression fingerprint, this can produce a conservative `STATEMENT_CHANGED` warning even for a definitionally equal type.
- **Repeated statements.** Quality reports now group active theorems with matching printed types and expression fingerprints under `quality.repeatedStatements`. For example, `derived` and `forwarded` appear together. A documented public wrapper can be appropriate. Grouping alone never changes the verdict.
- **Workflow.** The companion review template accepts optional `probes` and `external_modules` maps from Lean names to reviewer explanations. A detector build change invalidates existing review stamps. An independent reviewer must revisit those designs. The upgrade grants no approval.
- **Trust.** A prefix does not authenticate a library. Fingerprints are change indicators. Protect the contract, pin dependencies and isolate unfamiliar builds. Importing Lean modules can run code. This detector does not sandbox them.
- **Open work.** More involved contradictions, opaque predicates, behavior outside selected examples and the correspondence between natural language and Lean can still require independent proofs or human review.
