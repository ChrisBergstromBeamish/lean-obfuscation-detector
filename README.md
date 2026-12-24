# Lean Obfuscation Detector

**Did the proof answer the original question?** This Lean 4 command-line tool
compares a compiled theorem with an independently written claim. It traces
the assumptions, definitions and lemmas the theorem actually references.
It runs locally without an AI model or a service.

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
