# Review every page as an argument

A reader should be able to open any page, say what it promises, follow the reasoning and explain the answer in a new case. Give every page its own question, blind reading, grade and report. Apply this to new articles and revisions, including technical pages.

| Page | Tell the reader what to expect | Show it | Say what follows |
| --- | --- | --- | --- |
| Summary | Ask the reader’s question and give the answer. | Explain the key idea with an example. | Return to the question and name the limit. |
| Numerical specification | Name the quantity, units and a checkable result. | Work from physical inputs through the formula. Change one input and test a boundary case. | State the number, how it changes and what it means. |
| Derivation | State the implication and its conditions. | Explain each step from the pinned claim. Show where each assumption enters. | State what follows and which converse remains open. |
| Other articles | Name the task and expected answer. | Give the shortest explanation that lets the reader do it. | Answer the original question and identify any open input. |

Open with the answer in ordinary language. Put symbols and tables where they save effort. End the argument with a sentence. References and optional appendices may follow. If readers must consult a sibling page to recover an essential step, supply it here. For a single article use the [same rubric](README.md) with a standalone plan.

## Decide what belongs before drafting

For every new page and every section rebuild, list the requested articles first. Use the current brief, specifications, scoped rules and the approved claim to decide what belongs. Treat the previous website as a notebook of ideas. A previous question, restriction, example or article earns a place only if it helps the current reader and has current support.

Ask of each proposed obligation, “Would we need this if the old website disappeared?” Check the answer against the current proof or specification. For example, a condition used to derive a wave law for a whole system need not apply to every small region where we evaluate a supplied energy density. Keep the conditions that the regional calculation actually uses.

Start with a blank article. Leave old overviews, site menus, numbering, sidebars, footers, next links and archives out of the drafts. Create or change a guide or sitemap only on an explicit request. Leave unrelated files untouched. In a rebuild compare the proposed file changes with the requested list before uploading. The review records belong in the source repository. Reader downloads contain the articles alone.

## Start a page set

Use this command when the request includes the three reading paths. It works in an empty folder with Python 3.10 or newer and Git. For a single article use the standalone review above and deliver only that article.

```sh
python publish.py start new-result "A reader's question" --section "Section name" --out SITE
```

This creates three linked HTML drafts and a plan in SITE. The optional section name is a label. No older page, template or index is input. Replace the TODOs and example claim. Existing destinations stop the command.

Each entry in `claims` needs a matching `evidence` entry. Set `file` relative to the proof repository, `match` to a unique exact quotation and `kind` to definition, premise, theorem, consequence or limit. Each theorem match names its Lean declaration. Set `reader_links` to the full revision-pinned premise, claim, proof and scope links. Put all four on every page. Keep the plan and the raw reading with the review for reproducibility.

## Where to look for a premise

For this physics library, check **Geometry and Collapse** first. They may contain all the premises we need. Check **Granularity** next, especially for limits on which packets or outcomes are allowed. We expect these three sources to cover most or all premises. Use that expectation to guide the search. Cite the passage that actually supplies each assumption, including any source outside those three.

Keep measurements separate from premises. If a result follows from premises already on file, record it as a direct consequence under its parent ID and show the deduction. If an input is still missing, name it and keep the claim conditional.

## One record for the three writers

1. Give the result a stable ID and pin the proof commit. Check the original question, primary sources, exact claims, proof build, definitions, dependencies, unresolved inputs and independent review. Reuse a catalog ID only if its meaning agrees. A proof about energy in a region and a proof about a detector's frequency band answer different questions.
2. Freeze a plain sentence for each claim in `<slug>-plan.json` before drafting. Classify evidence as definition, premise, theorem, consequence or limit. Point to one exact, unique passage per entry. List the indispensable reasoning steps independently of the article. Use the same labels across all three pages. In the public plan, cite only publishable sources. Keep raw conversations and internal paths private.
3. Assign three sibling HTML files in the plan. On each, mark `<main data-page="specification">`, `derivation` or `summary`. Mark the relevant blocks with space-separated `data-claim` IDs. Name the required claims for each role. Keep navigation inside main, outside the story. Link only the requested siblings locally. Pin proof URLs to the same revision. For other primary sources, list the specific HTTPS addresses in the optional `references` array. A source link does not authorize another article.
4. Work on the specification and derivation in parallel. Reconcile the equations, symbols, units, example and limits, then write the story. An assumption that changes during writing goes back to the source owner. Correct the smallest affected passage and repeat the affected checks.

## A · Numerical specification

**Can someone reproduce the answer without guessing a convention?** Use the current numerical specification below. Start with the quantity the reader wants to calculate.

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

### Place the proof links and the grade

On the overview, numerical specification and derivation, group **Lean proof chain**, **Download and test** and **Related proofs** at the left edge, in that order. Place **AI Slop grade · N/100** at the far right, right-aligned. Keep the reading and keyboard order the same as the visual order. The grade opens that page’s full review in a popup.

On a narrow screen, stack or wrap the proof links on the left and keep the grade on the right. Check both edges, all four targets, keyboard focus after closing the review and the displayed score against that article’s report. Keep the controls outside the graded story.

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
python publish.py check SITE/topic-plan.json --proof-root LEAN
python publish.py pack SITE/topic-plan.json --proof-root LEAN --output Articles.zip
```

Report validates all three readings before updating any marked slot. A failed review leaves the previous scores untouched. Check is read-only and rejects stale reviews and displays. Use the optional read-only `check --guide PATH` only for a separately requested guide. It verifies the links and corresponding grades without modifying the guide.

Pack checks the current reports and creates a new ZIP from the plan's page list. Keep every grade and explanation in its own HTML file. Omit links to local review records, extra indexes, previous articles and the sitemap. Extract the ZIP into an empty directory. Verify the exact file list, internal links, calculator and reports. Open the summary first. Check that the proof links clearly identify their online destinations.

Verify arithmetic, proof approval, desktop and phone layouts, navigation and links. An editorial grade confers no proof approval. Verify the remote files after uploading and the public links after merge.
