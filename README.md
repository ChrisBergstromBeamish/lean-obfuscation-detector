# Lean Obfuscation Detector

**Did the proof answer the original question?** This Lean 4 command-line tool
compares a compiled theorem with an independently written claim. It traces
the assumptions, definitions and lemmas the theorem actually references.
It runs locally without an AI model or a service.

## Riemann Hypothesis audit

Agents running the [Riemann proof audit](RIEMANN_AUDIT.md) should start with
the pinned revision and controls in that guide. Return the completed
[report template](RIEMANN_REPORT.md) with the raw evidence, including any
checks that could not finish.

## Does an expanded formalization preserve the original problem?

The new **semantic** command checks two independently frozen Lean requests.
The first asks for the original answer. The second requires the expanded
answer and a proof that every admitted input and every observable
input–output pair is preserved in both directions. The final theorem must
use that exact certificate. Ordinary `check` keeps its original meaning.

In [the example](SemanticClaims.lean), the public input starts at one and
an internal index starts at zero. [Lean proves](SemanticCases.lean) that
hiding the index preserves the public relation. It also establishes three
counterexamples to weaker tests. Two claims can both be true while one loses
an input. Two tables can have identical output ranges while their rows
differ. Even identical graphs can conceal an extra input with no output.

The certificate must also show a model for which the question fails. A
question that ignores its model cannot have one. An expansion that Lean
finds equal to the original by definition is refused. Every report ends
with what it leaves to the reviewer.

```sh
lake build lean-audit AuditCases SemanticCases SemanticLaws
lake exe lean-audit freeze SemanticClaims SemanticClaims.question question.json --as SemanticCases.answer --scope SemanticAudit --probe SemanticClaims.admitsOne --probe SemanticClaims.admitsZero
lake exe lean-audit freeze SemanticClaims SemanticClaims.obligation bridge.json --as SemanticCases.certificate --scope SemanticAudit
lake exe lean-audit semantic SemanticCases SemanticCases.answer question.json bridge.json --scope SemanticClaims --scope SemanticAudit
lake env lean CheckSemantic.lean
lake env python test_semantic.py -v
lake env python test_fingerprint.py -v
```

Use fresh contract paths. For an actual review, keep both source definitions
and both contracts under independent control. Only load trusted projects or
use an isolated disposable environment. A clean result depends on how the
reviewer defined the model, projection and observable outcomes. The command
requires a supplied proof and a narrow return form. Other valid proofs may
need an explicit adapter.

See [the technical guide](readme.txt) for the mathematics, proof obligations,
failure codes, scope and limits. [SemanticAudit.lean](SemanticAudit.lean)
defines the certificate. [SemanticLaws.lean](SemanticLaws.lean) proves the
symmetric-difference and partial-function criteria.

## Strict review of a submitted proof

Use separate controls for the claim and the evidence offered for it.
A proof can satisfy a weaker claim after a definition in an import changes.
The regression in [domain_control.py](domain_control.py) shows a counterexample
that disappears even though the reviewed claim file stays identical.

```sh
lake build lean-audit AuditCases
lake env python test_cli.py
lake env python domain_control.py
lake exe lean-audit check AuditCases AuditCases.carried --expect AuditCases.requested --strict
```

The last command intentionally exits 1. Both `carried` and `derived` prove
the requested result. Only the former includes a certificate whose first
component is automatic. A warning calls for a review of what the explanation
attributes to that component.

**Compatibility change.** Strict mode requires `--expect` or `--contract`.
It also requires a decision for external dependencies outside the
toolchain's `Init` modules. It follows the reviewed claim and its tests as
well as the proposed theorem.
Use `--scope` for project modules, including every module defining the
claim. Freeze with the same coverage. Only after verifying an external
library independently, use `--allow-external PREFIX` to stop inspection there.
Repeat for additional module prefixes. The flag also turns on this boundary
check in exploratory mode. A prefix covers a module and its submodules.
Module names cannot authenticate a package. Pin sources and isolate builds.
In particular, a trusted prefix can hide changes behind it.

The JSON report maps boundary names to owning modules in `externalModules`.
An empty string means unknown origin. `allowedExternal` lists the effective
prefixes. In quality mode `quality.repeatedStatements` groups reached theorems
with matching printed types and expression hashes. These are review leads
and do not change the verdict. A check collects the transitive axioms of
its target once. Full exports retain the per-declaration lists.

`PREDICATE_ALWAYS_TRUE`, `PREDICATE_ALWAYS_FALSE` and
`REFLEXIVE_PREDICATE` concern transparent definitions at arbitrary arguments.
The kernel reduces the body with fresh variables. `EMPTY_DOMAIN` and
`TRIVIAL_CONCLUSION` concern the target with its actual arguments.
The first recognizes domains reducing to False, Empty or PEmpty. The
second recognizes True and identical sides of an equality or equivalence
after exposing the head. `CONTRADICTORY_GUARDS` checks for a premise and
its direct negation together in the target. More complex contradictions
can still go undetected.
A legitimate general theorem can specialize to a trivial case. Inspect
the path before drawing a conclusion. Inactive definitions do not trigger
these findings. `UNREVIEWED_MODULE` is a coverage failure.
An unfinished comparison requires review.

The tests and implementation are original. See [Lean proof X-ray](https://github.com/altunsumerve/lean-proof-xray)
for structural comparison, [axiom-audit](https://github.com/leanprover-community/axiom-audit)
for sharing dependency work, [lean-tcb](https://github.com/OathTech/lean-tcb)
for reviewing definitions and [Comparator](https://github.com/leanprover/comparator)
for independent challenge comparison and replay. This detector does not
replace a trusted challenge or an independent proof checker.

### Freeze boundary tests with a claim

Place the tests in the independently reviewed module. For example, `Rules`
can define `accepts (s : Nat) : Bool := decide (Eligible s)`. In `Claims`
write `def acceptsThree : Bool := accepts 3`. Then run

```sh
lake exe lean-audit freeze Claims requested reviewed.json --as answer --scope Rules --probe acceptsThree
lake exe lean-audit check Submission answer --expect requested --scope Claims --scope Rules --contract reviewed.json --strict --json
```

Repeat `--probe` for positive and negative examples. Use closed Bool
definitions reducible by the kernel. The report gives the reviewed and
observed values under `probes`. A result change, a changed test expression
or a missing or irreducible test blocks a contract check. A changed
implicit argument can also change the expression. Both findings can occur
together. Freeze prints each value, so compare it with the original question.

Use the same pinned Lean toolchain throughout. A stable result at selected
inputs cannot prove domain equivalence. Keep the claim, contract, build
and dependency decisions under separate review. See [the release notes](RELEASE_NOTES.md)
and run `lake env python release_examples.py` to reproduce the examples.

## Review the writing

[Grade a whole article](prose-review/README.md) against an independent reading and the claims behind it. [Publish a numerical specification, derivation and summary](prose-review/WORKFLOWS.md) from one pinned record. These Python tools run separately from the Lean audit.

## Try it

Install Lean with elan. The repository pins the toolchain. From this directory run

```sh
lake build lean-audit AuditCases
lake exe lean-audit check AuditCases AuditCases.derived --expect AuditCases.requested
lake exe lean-audit check AuditCases AuditCases.viaDefinition
lake exe lean-audit check AuditCases AuditCases.narrowed --expect AuditCases.unrestricted
```

The last command deliberately exits with code 1. The submitted theorem
covers signals up to one. The requested statement covers **every** signal.
At input two, the detector in the example returns one. Lean proves that
counterexample in [AuditCases.lean](AuditCases.lean).

| Example | What the review finds |
| --- | --- |
| `derived` | Two arithmetic lemmas establish the requested claim. |
| `viaAxiom` | The type matches. A helper relies on a custom axiom. |
| `viaDefinition` | The proof receives its conclusion through two aliases. |
| `viaField` and `viaInstance` | A record or an instance supplies the conclusion. |
| `inactive` | The proof ignores a hypothesis that states the goal. |
| `missingReading` | A named input already assigns `none` to the reading. |
| `narrowed` | A new bound excludes the counterexample. Supply the original claim to catch it. |

For example, the shortest path to an extra axiom is

```text
AuditCases.viaAxiom → AuditCases.factoryReport → AuditCases.factoryClaim
```

## Use on a real project

See [readme.txt](readme.txt) for the agent protocol, scope selection,
frozen contracts, JSON, exit codes and regression tests. Keep the reviewed
claim outside the proof author's control. Build and load trusted code only,
or run the whole audit in an isolated environment.

A warning asks for review. Ordinary abstraction, conditional theorems and
unused infrastructure can be legitimate. A clean report cannot establish
intent or show that the formal claim captures a natural-language problem.
