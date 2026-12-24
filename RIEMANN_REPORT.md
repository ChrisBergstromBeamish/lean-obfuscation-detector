# Riemann proof audit report

**Bottom line:** [In two sentences, state the strongest supported finding, the exact revision, and the most important limitation.]

**Overall:** [Confirmed mismatch / Review needed / Incomplete / No issue found within stated scope]

Use “Confirmed mismatch” only for a demonstrated discrepancy with a trusted reference or a reproducible proof failure under correctly matched conditions. Name the exact discrepancy. If a required check is unresolved, make that visible in the headline even if a separate finding is confirmed. A missing import, a timeout or an unmatched toolchain is a coverage or execution problem.

## Reproduction

| Item | Recorded evidence |
|---|---|
| UTC start and end, machine, RAM, disk, time limits | |
| Target repository, branch, SHA and clean working tree before and after | |
| Detector version, source SHA, binary hash and guide SHA | |
| Lean and Lake versions, manifest hash, Mathlib and other dependency revisions | |
| Build type, cache provenance, source changes, isolated environment | |
| Reference statement, frozen export and configuration hashes, reviewer and origin | |
| Evidence bundle location and checksums | |

## Verdicts

Use PASS, FINDING, INCOMPLETE or NOT RUN. Give a reason for every skipped check. Link the raw evidence for each row. Separate the two public RH targets. Do not average the results.

| Check | Verdict | Evidence, exit status and scope |
|---|---|---|
| Detector regression suite and positive and negative controls | | |
| Target build and cache provenance | | |
| Intended statement versus reviewed Mathlib definition | | |
| Named theorem type and transitive axioms | | |
| Explicit formulation type and transitive axioms | | |
| Strict detector, primary theorem | | |
| Strict detector, explicit theorem | | |
| Local module coverage and external dependencies | | |
| Project challenge comparison | | |
| Independent reference comparison | | |
| Sandboxed replay, one row per kernel | | |
| Helper premise and New.grh dependency trace | | |
| Unconditional certificates, vacuity and other obfuscation leads | | |
| Other editions or GRH results, if examined | | |

## Statement and coverage

- Record the exact Lean statements. Match each quantifier, domain, function, exception and conclusion against the reviewed claim. State whether a bound or extra premise was found.
- Give the actual axioms per target. Identify any path to a placeholder or additional axiom. Distinguish a challenge placeholder from a submitted proof dependency.
- List inspected modules, every approved external prefix with evidence, and each unresolved boundary. Record the active count and warnings and errors by code for each scan. State whether any domain examples were actually run.
- Identify the source of every comparison baseline. Explain any dependency shared with the submission and what protects it against drift.

## Findings and reviewed leads

Repeat for every distinct finding. Group identical warnings with a count, affected declarations and raw evidence index. If none, state which checks completed and what remains outside scope.

### F01 — [Short description]

- **Classification and confidence:** [confirmed discrepancy / unreviewed dependency / explanatory concern / benign / unresolved]
- **Target and location:** [SHA-pinned source link with lines, declaration, file and module]
- **Dependency path:** [public theorem → helper → exact definition or assumption, including arguments and whether the path is through statement or proof]
- **Expected / observed:** [precise mathematical difference, detector code and original JSON entry]
- **Reproduction:** [command, exit code, minimal example, witness or isolated diff]
- **Impact:** [does it change the claim, add a premise, affect only the explanation or leave that unknown?]
- **Strongest alternative explanation and test:** [what would distinguish the interpretations?]
- **Disposition:** [resolved, open, proposed correction or next check]

## What remains open

List each unfinished check, why it stopped, what is still known, and the exact command and prerequisites for resuming. Include an explicit statement of what this audit does and does not establish for this revision.
