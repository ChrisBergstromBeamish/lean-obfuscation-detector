# Review a Lean chain

The optional `--quality` flag compares a compiled proof with a reviewer’s plan. Ordinary checks work without it. A separately reviewed Lean claim answers what the proof must establish. The JSON plan names the theorem and the helper functions to inspect. The detector reads the actual calls from the compiled environment.

## Try a complete example

Run these commands from the detector checkout.

```sh
lake build lean-audit AuditCases
lake exe lean-audit check AuditCases AuditCases.derived --expect AuditCases.requested --quality chain-review/example.json --json
lake env python test_cli.py
```

The input for this example is

```json
{
  "schema": 1,
  "target": "AuditCases.derived",
  "inspect": [],
  "allowedHelpers": ["AuditCases.liftSignal", "AuditCases.retainBoost"],
  "facades": []
}
```

The module containing the theorem is already inspected. Add imported module prefixes in `inspect`. Include every approved local theorem in the transitive closure in `allowedHelpers`. Use `facades` only for intentional public names that forward a theorem with the same type. Document why a facade exists. Its dependencies are still checked.

The output includes the existing statement, binders, axioms, findings, shortest paths, source locations and a new `quality` object. For the example, the key fields are

```json
{
  "status": "NO_FLAGS",
  "typeMatches": true,
  "quality": {
    "generality": "MATCHED",
    "scope": "NO_FLAGS",
    "elegance": "NO_FLAGS",
    "helpers": ["AuditCases.liftSignal", "AuditCases.retainBoost"],
    "unplanned": [],
    "forwarders": [],
    "unusedHypotheses": []
  }
}
```

## What requires action

| Question | Evidence | Action |
|---|---|---|
| Did we prove only a specific case? | A failed kernel comparison and fewer input binders or more conditions than the independent claim | `POSSIBLE_SPECIALIZATION` points to the difference. Test an excluded case. Keep a valid instance as an instance. |
| Did we expand the assignment? | Extra inputs or removed conditions on a mismatch, or an unplanned active theorem within inspection scope | `POSSIBLE_EXPANSION` or `UNPLANNED_HELPER`. Require a reason and a caller. A stronger theorem can still supply the original claim through a checked application. |
| Can the chain be simpler? | An unused hypothesis or a direct theorem call with an identical displayed type and type fingerprint | Consider removing the assumption or forwarding layer. Keep necessary abstractions. A short proof is no guarantee of a good abstraction. |

A type mismatch or failed frozen contract blocks acceptance of the submitted claim. Binder counts describe possible reasons and cannot establish a direction of logical implication. Kernel comparison alone may reject equivalent formulations. Check a bridge separately. Missing independent claims return `UNCHECKED` and a review warning. An arbitrary pre-approved narrow goal can still match. The reviewer must check the natural-language objective and applicability.

A previously absent helper is a question for review. The detector cannot infer whether physics requires it. A single new branch may account for several transitive helpers. Definitions, external calls and inactive declarations remain available in the main report. In schema 1 the allowlist is limited to traced local theorems. Use a frozen contract for required and forbidden references and changed definitions. Preserve the reviewer’s contract and the inspection boundary independently of the proof author.

A warning produces `REVIEW` and exit 0 by default. Use `--strict` to make warnings block with exit 1. Errors block with exit 1. Invalid policy or invocation yields exit 2. An incomplete run gives no verdict.

## Physics inventory and pilot policies

`chain-map.json` maps the three main entry points, source pages, earlier directories and the locations of the five premise files. Run `python chain-review/inventory.py SITE_CHECKOUT THEORY_CHECKOUT` for a read-only source inventory. It compares duplicate bytes and named page links. It checks presence only for context-only material. Module import names are source hints. The compiled detector performs the dependency check.

Use each pilot policy in the site Lean environment after building the exact source revision. For example, run `lake env AUDITOR check GravityChain GravityChain.Level2.gravityFromTheOverlap --quality PATH/gravity.json --json` with AUDITOR replaced by the absolute executable and PATH/gravity.json replaced by the full path to the gravity policy. Use `dark.json` and `wave.json` for the other targets. These starter lists describe proposed boundaries for discussion. No independent acceptance contract ships with these examples. Never generate one from the submitted theorem to clear a warning.

The project database supplies versioned roots and sourced observations. The Lean proof consumes typed states, measures and proofs. JSON carries references, identities and audit data. A graph entry alone cannot prove that a physical assumption is justified.

## Reviewing new premises and open obligations

Use a separate reviewed Prop and freeze the contract before the builder starts. For schema 2 add `"schema": 2` and `"allowedDefinitions": []` to the quality plan. List the expected qualified definitions and instances alongside the existing `allowedHelpers` and `facades`. Include every relevant local module in the inspection boundary. Use `--expect`, `--contract`, `--quality`, `--strict` and `--json` together for acceptance.

Inspect `quality.premises` for proposition and instance arguments, including helpers. `NEW_PREMISE_CANDIDATE` asks which additional restriction entered. `OPEN_OBLIGATION` asks what remains unproved against the independent claim. A single submission may trigger both. `UNPLANNED_DEFINITION` and `UNUSED_PLAN_ENTRY` require checking the smallest sufficient design. Review the evidence before changing the plan. A clean structural comparison still needs an independent check of the physical meaning and necessity of each premise.
