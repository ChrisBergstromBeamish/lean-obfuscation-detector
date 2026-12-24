# Publishing a result in three pages

Run this loop after the proof loop. A proof can pass while publication is still blocked. Start from the question a reader asked. Finish when someone who missed the discussion can explain the answer, reproduce a calculation and find the exact claim.

## Start a page set

With Python 3.10 or newer and Git installed, run from this directory. Substitute the site's math folder for MATH. Use an existing numerical specification for typography and a page in the intended section for navigation. Choose a fresh slug.

```sh
python publish.py start new-result "A reader's question" --section "Section name" --template MATH/11.2_granularity.html --nav MATH/dark-matter.html
```

This creates three linked HTML drafts and a plan in MATH. Existing destinations stop the command. Both source pages remain unchanged. Replace the TODOs and the sample RESULT claim, remove any inherited links that no longer fit, and check the section menu. The generator expects the site's sibling HTML structure. For a new site use equivalent markup with the same roles and anchors.

Each entry in `claims` needs a matching `evidence` entry. Set `file` relative to the proof repository, `match` to a unique exact quotation and `kind` to definition, premise, theorem, consequence or limit. Each theorem match names its Lean declaration. Set `reader_links` to the full revision-pinned premise, claim, proof and scope links. Put all four on the summary. Keep the plan and the raw reading with the review for reproducibility.

## One record for the three writers

1. Give the result a stable ID and pin the proof commit. Check the original question, primary sources, exact claims, proof build, definitions, dependencies, unresolved inputs and independent review. Reuse a catalog ID only if its meaning agrees. A proof about energy in a region and a proof about a detector's frequency band answer different questions.
2. Freeze a plain sentence for each claim in `<slug>-plan.json` before drafting. Classify evidence as definition, premise, theorem, consequence or limit. Point to one exact, unique passage per entry. List the indispensable reasoning steps independently of the article. Use the same labels across all three pages. In the public plan, cite only publishable sources. Keep raw conversations and internal paths private.
3. Assign three sibling HTML files in the plan. On each, mark `<main data-page="specification">`, `derivation` or `summary`. Mark the relevant blocks with space-separated `data-claim` IDs. Name the required claims for each role. Keep navigation outside main. Link all three pages to each other. Use relative links for the site and pin every GitHub proof URL to the same revision.
4. Work on the specification and derivation in parallel. Reconcile the equations, symbols, units, example and limits, then write the story. An assumption that changes during writing goes back to the source owner. Correct the smallest affected passage and repeat the affected checks.

## A · Numerical specification

**Can someone reproduce the answer without guessing a convention?** Adapt the Granularity numerical template. Keep its original file intact.

- Lead with the result and formula. Use a title containing Specification. Start the numbered sections with 1. Validation (#validation), linking just Derivation and Lean proof chain on separate lines. Point to the sibling derivation and its #lean-proof-chain index of pinned declarations. Follow with 2. Premises (#premises).
- Define the object, inputs (#inputs), units and signs. Distinguish supplied values, fitted parameters, fixed constants and outputs. Give the observer, domain, directions, measure and restrictions that justify any reduction.
- Show equations (#equations), conditions (#conditions), results (#results), worked substitution (#example) and open inputs (#limits). Give a second case that changes one input. Recompute independently, including the zero case and invalid inputs. Check dimensions, precision and the meaning of a zero result. Check both validation destinations in the built site.

## B · Written derivation

**Can a reader reconstruct the proof with the same scope?** Start from the independent theorem statement, then read its proof. List definitions and physical premises (#premises) where they enter. Order the argument by the actual dependencies (#argument). For each step identify the input, operation, reason and output. Keep exact quantifiers, the admitted domain, exceptional cases and signs. Show how a reported quantity follows from the full state. Mark the boundary between mathematics and physical interpretation. Put the strongest unproved converse or missing input in #limits. Map each step in #lean-proof-chain to a pinned claim and proof. Compare the simplified text with the formal statements again. Reject a substitution that changes what is being tested.

## C · Summary and narrative

**Can a reader explain what changed and why?** Keep three independent reading paths. Make the main story stand on its own. Put formulas and the worked appendix after it, and link to technical reasoning and the formal claim for readers who want them.

- Use `<article id="story">` with unique paragraph IDs. Every paragraph has one or more data-claim labels. Open with the problem and the answer. Explain the shortest route to the result, including the insight that helped the author. Close by answering the original question again with the precise limit. Avoid internal project jargon, compulsory analogies, padded previews and claims of priority. Never invent history.
- Include direct links to the proof, its actual premises (#premises), limitations (#limits) and derivation. Explain the symbols and how to use the formulas (#use). Provide a reproducible, explicitly labelled worked appendix (#example). Distinguish assumed numbers from observation. Keep the review slot outside the article, between `<!-- begin prose report -->` and `<!-- end prose report -->`.
- A new reader sees only the article and supplies the argument and a fresh transfer question. An independent reviewer then gets the frozen plan and sources. Check every assertion, name any missing reasoning, and try deleting each paragraph. Give the shortest honest explanation. Separate defects in the proof, drift in the article and wording. See [the grading instructions](README.md). After any substantive edit repeat the blind reading and grade. Keep a shorter version only when readers can still state the conditions and the answer.

## D · Run and release

Use the three versioned JSON records beside the pages. Copy the structure from the [dark-matter pilot](https://github.com/ChrisBergstromBeamish/yang-mass-gap/tree/bare-wave-pages/docs/lean-proofs) using a fresh slug and independent judgments. Keep a local clone of the proof repository containing the specified commit. All commands run from this directory, with the project paths substituted.

```sh
python publish.py inspect SITE/topic-plan.json --proof-root LEAN
python grade.py SITE/topic.html --plan SITE/topic-plan.json --json
python grade.py SITE/topic.html --plan SITE/topic-plan.json --blind SITE/topic-blind.json --json
python grade.py SITE/topic.html --plan SITE/topic-plan.json --blind SITE/topic-blind.json --review SITE/topic-review.json
python publish.py report SITE/topic-plan.json --proof-root LEAN
python publish.py check SITE/topic-plan.json --proof-root LEAN --guide SITE/section.html
```

The first command verifies the three roles, local anchors, declarations and exact evidence using Git. Record its `page_versions` fingerprints in the independent review. Incomplete grade runs supply hashes for the next reviewer and exit nonzero. A reviewer must reassess changed text before updating a fingerprint. The report command writes only the summary's marked slot after an eligible review. Check is read-only. It detects stale pages, plan, blind record or published score. No command grants a physics verdict or pushes to GitHub.

Before release, compare the site's intended page list against what was actually checked. Inspect mobile and desktop, print, navigation, empty links and cited section anchors. Link the result from the section guide with its current grade, report, premises and limits. Show that 100 is best. With --guide the check requires relative links to the three pages plus a link to the summary’s #prose-review with its exact score such as 94/100 in the link text. Omit --guide during drafting. The score belongs to one article. Submit the complete change for review, verify the remote tree, then check the deployed links after merge. Reopen downstream checks when their source changes.
