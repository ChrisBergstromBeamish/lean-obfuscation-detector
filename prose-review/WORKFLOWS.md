# Review every page as an argument

A reader should be able to open any page, say what it promises, follow the reasoning and explain the answer in a new case. Give every page its own question, blind reading, grade and report. Apply this to new articles and revisions, including technical pages.

| Page | Tell the reader what to expect | Show it | Say what follows |
| --- | --- | --- | --- |
| Summary | Ask the reader’s question and give the answer. | Explain the key idea with an example. | Return to the question and name the limit. |
| Numerical specification | Name the quantity, units and a checkable result. | Work from physical inputs through the formula. Change one input and test a boundary case. | State the number, how it changes and what it means. |
| Derivation | State the implication and its conditions. | Explain each step from the pinned claim. Show where each assumption enters. | State what follows and which converse remains open. |
| Other articles | Name the task and expected answer. | Give the shortest explanation that lets the reader do it. | Answer the original question and identify any open input. |

Open with the answer in ordinary language. Put symbols and tables where they save effort. End the argument with a sentence. References and optional appendices may follow. If readers must consult a sibling page to recover an essential step, supply it here. For a single article use the [same rubric](README.md) with a standalone plan.

## Start a page set

With Python 3.10 or newer and Git installed, run from this directory. Substitute the site's math folder for MATH. Use an existing numerical specification for typography and a page in the intended section for navigation. Choose a fresh slug.

```sh
python publish.py start new-result "A reader's question" --section "Section name" --template MATH/11.2_granularity.html --nav MATH/dark-matter.html
```

This creates three linked HTML drafts and a plan in MATH. Existing destinations stop the command. Both source pages remain unchanged. Replace the TODOs and the sample RESULT claim, remove any inherited links that no longer fit, and check the section menu. The generator expects the site's sibling HTML structure. For a new site use equivalent markup with the same roles and anchors.

Each entry in `claims` needs a matching `evidence` entry. Set `file` relative to the proof repository, `match` to a unique exact quotation and `kind` to definition, premise, theorem, consequence or limit. Each theorem match names its Lean declaration. Set `reader_links` to the full revision-pinned premise, claim, proof and scope links. Put all four on every page. Keep the plan and the raw reading with the review for reproducibility.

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

## D · Run the same review on every page

1. Freeze a purpose and the essential steps for **each** page under `readings.summary`, `readings.specification` and `readings.derivation`. Each object has `purpose` (text) and `essential` (a list). Move the old summary fields there when upgrading. The author, claims, required IDs by role, evidence, proof revision and direct proof links stay in the shared plan.
2. Wrap the entire explanation in `<article id="story">` on each page. Give each paragraph, list item, formula (`div.dm`) and technical table row (including column labels) an ID and `data-claim`. Keep essential math and numbers inside the reading. Use navigation for utility links. Include the proof, premises and limitations on each page. Keep the report slot inside main and outside the article.
3. Give a fresh reader only the output of `--reading`. Check that the extraction includes all substantive text. Before revealing the plan, record the purpose, reasoning, uncertainty and answer to a fresh case. For a specification require a different calculation. For a derivation ask what changes when an assumption is removed. Use a fresh reading for each page.
4. Compare the reading with the plan and evidence. Apply the [seven checks](README.md#grade-the-seven-checks). Cite the passage, name any concealed gap, explain the missing inference and give the smallest repair. Report changes to the question, units, signs, scope or conclusion under drift. Try cutting each paragraph. Record the shortest complete explanation.
5. Count essential reasoning steps, steps recovered and avoidable operations. The ratio is recovered / (essential + avoidable). Keep details that let readers reproduce an answer. Word count cannot measure understanding.
6. Require at least **90/100 on each page**. Any missing essay role, concealed central gap or missed essential step blocks publication. Never average grades. Revise the affected text and repeat its reading. A shared plan change requires rechecking all three reviews.

### Reproduce the checks

From this directory, let SITE be the page folder, LEAN the local proof checkout and PAGE each actual HTML filename without its extension. Start with inspect, then repeat the reading and grading commands with each PAGE. The input records follow the [review schema](README.md#input-records).

```sh
python publish.py inspect SITE/topic-plan.json --proof-root LEAN
python grade.py SITE/PAGE.html --reading
python grade.py SITE/PAGE.html --plan SITE/topic-plan.json --json
python grade.py SITE/PAGE.html --plan SITE/topic-plan.json --blind SITE/PAGE-blind.json --json
python grade.py SITE/PAGE.html --plan SITE/topic-plan.json --blind SITE/PAGE-blind.json --review SITE/PAGE-review.json
```

Both records name the matching `role`. In each review put only that role and its fingerprint from inspect in `page_versions`, e.g. `{"specification":"<digest>"}`. An incomplete grade deliberately exits 2 while supplying hashes. Give the blind reader no author notes, claim IDs or previous scores.

```sh
python publish.py report SITE/topic-plan.json --proof-root LEAN
python publish.py check SITE/topic-plan.json --proof-root LEAN --guide SITE/section.html
```

Report validates all three readings before updating any marked slot. A failed review leaves the previous scores untouched. Check is read-only and rejects stale reviews and displays. The section guide should link each page and its own #prose-review with that score (e.g. 94/100) in the link text. Show that 100 is best. Omit --guide while drafting.

Verify arithmetic, proof approval, desktop and phone layouts, navigation and links. An editorial grade confers no proof approval. Verify the remote files after uploading and the public links after merge.
