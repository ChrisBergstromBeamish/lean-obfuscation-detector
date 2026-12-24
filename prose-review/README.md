# Prose review

Can an independent reader recover the promised idea and use it in a new situation?
This local Python 3 tool extracts the essay, finds passages worth inspecting and
checks the review against the exact reading and plan. A prose recommendation
says nothing about proof validity, correctness of the subject, or permission to publish.

From the repository root, try an existing UTF-8 HTML page.

```sh
python -B prose-review/grade.py page.html
python -B prose-review/grade.py page.html --json
python -B -m unittest discover -s prose-review
```

Without a review the first two commands intentionally exit **2**. Inspect
`blocks`, `diagnostics`, `errors` and `page_sha256`. A repeated sentence,
a long paragraph, a claim of obviousness or a closing paragraph with different
vocabulary signals where to look. None proves a defect or earns points.

## Choose the scope

For a section rebuild, start with the requested articles and their current specifications. Older pages can suggest ideas. Check each proposed obligation against today's question and evidence. Leave old menus, overviews and unrelated articles alone. The [article workflow](WORKFLOWS.md) starts in an empty directory and can package only the reviewed HTML pages.

## Run an independent review

Every article needs a beginning that answers a question, a body that explains it and a closing that says exactly what follows. Treat numerical specifications and derivations as articles. Run the [publication loop](WORKFLOWS.md) for every role separately. A summary score belongs only to that summary.

Use `python prose-review/grade.py page.html --reading` for the reader copy. Use `--role specification` (or summary or derivation) to verify the role in main. On technical pages the reader receives formulas and table rows inside the story. Check the displayed math against the extraction before review. Keep controls, references and report panels outside the argument.


1. Freeze a plan before writing. Use the intended reader's background to decide
   which reasoning steps are indispensable. Keep it outside the writer's control.
2. Give a fresh reader only the extracted narrative in order, with no plan,
   claim labels, score, prompts from the author or prior reports. Record their
   interpretation in their own words. Have them try a new case and explain the
   answer. Record uncertainty or failure faithfully. Freeze the reading before
   revealing the plan.
3. Compare that reading with the plan and the page. The same reader may now
   review. Use distinct role names for the writer and the independent reader.
   Locate passages using the IDs in `blocks`. Never edit a reading to fit a plan.
4. Take the three input hashes from the first command below. Complete the review
   and run the second command. Omit `--json` for a human-readable report.

```sh
python -B prose-review/grade.py page.html --plan plan.json --blind blind.json --json
python -B prose-review/grade.py page.html --plan plan.json --blind blind.json --review review.json --json
```

The first command still exits 2. The second exits **0** for `recommend` when
the total is at least 90 with no blockers, **1** for a scored `revise`, or
**2** for `incomplete` with a null total. Never treat a missing score as zero
or reuse an earlier recommendation. Rerun before publication and compare the
current output with any displayed report. Freeze the review hash separately.

## Grade the seven checks

| Check | Points | What earns full credit |
| --- | ---: | --- |
| Essay | 20 | The opening promises one answer, the body explains it, and the close returns to the same question with an answer. |
| Purpose | 10 | The blind reader names what they can now understand or do and why it matters. |
| Understanding | 20 | The reader can reconstruct the reasoning, assumptions and limits without repeating the author's slogans. |
| Drift | 20 | Every claim keeps the original meaning, conditions, direction, strength and scope. Compare actual sentences with the plan. |
| Efficiency | 10 | The reader recovers the essential reasoning with no avoidable extra work. |
| Transfer | 10 | The blind reader explains the outcome of a genuinely different case, including any limit on what can be inferred. |
| Deletion | 10 | Removing each candidate passage loses a necessary link, useful explanation, qualification or return. |

For the six judgment scores give zero for a failed test, half for a partial
result and full marks for complete evidence. Explain intermediate points,
locate every deduction and say what would fix it in `why`. For deletion,
mentally cut each paragraph and test the remaining explanation. Name the
weakest candidate even if all survive. Report removable blocks in `remove`.
A removable block costs at least one point.

An absent essay role zeros the essay score and blocks recommendation.
A clearly disclosed limit earns credit. A concealed gap costs at least one
understanding point. Describe every such gap and block recommendation if
the central explanation depends on it. Include the shortest honest explanation
that retains the mechanism, scope and limits.

For efficiency use the same unit throughout, one reasoning step. Count each
indispensable step once. Count extra operations the text forces on the reader,
such as resolving a renamed concept or searching backwards for a missing link.
Cite the passage and describe each extra operation. An example that saves work
is valuable. Word count alone gives no credit. For N planned steps, R recovered
by the blind reader and E avoidable operations, `ratio = R / (N + E)`.
This equals essential complexity divided by actual effort when all steps
are recovered. Earn `floor(10 × ratio)`. Missing steps stay in the denominator
and block recommendation. Do not inflate N by splitting one inference into
synonyms. Check the plan's necessity and the reader's evidence independently.

## Input records

The [test fixture](test_grade.py) contains a complete worked example with HTML
and all three records. In the abbreviated examples below replace the digest
placeholders with actual CLI output. Other top-level metadata is allowed.

`plan.json`

```json
{
  "author": "writer",
  "purpose": "Explain how two readers can share a copy.",
  "claims": {"loan": "Readers take turns."},
  "essential": ["Only one borrower can hold the copy.", "A return frees the copy."]
}
```

`blind.json`

```json
{
  "reader": "fresh reader",
  "page_sha256": "<page digest>",
  "purpose": "Share one copy.",
  "explanation": "I can borrow it when the current reader returns it.",
  "transfer_question": "Can a third reader take it before the first return?",
  "transfer_answer": "No. The first borrower still has the only copy."
}
```

`review.json`

```json
{
  "reviewer": "fresh reader",
  "page_sha256": "<page digest>",
  "plan_sha256": "<plan digest>",
  "blind_sha256": "<reading digest>",
  "shortest_explanation": "Each return frees the only copy for the next reader.",
  "gaps": [],
  "effort": {"recovered": [1, 2], "extra": [], "why": "The reader correctly names who must return what."},
  "checks": {
    "essay": {"points": 20, "evidence": ["a", "b", "c"], "why": "Turns answer the opening question.", "promise": "a", "explain": "b", "return": "c"},
    "purpose": {"points": 10, "evidence": ["a"], "why": "The reader identifies the sharing problem."},
    "understanding": {"points": 20, "evidence": ["b"], "why": "The reader explains how the next loan becomes possible."},
    "drift": {"points": 20, "evidence": ["b"], "why": "There is still only one copy."},
    "transfer": {"points": 10, "evidence": ["b"], "why": "The reader rules out a third simultaneous loan for the right reason."},
    "deletion": {"points": 10, "evidence": ["b"], "why": "Cutting the return would hide when borrowing becomes possible.", "remove": []}
  }
}
```

- Cite the first prose block for `promise`, an interior one for `explain`,
  and the last for `return`. Include each in `evidence`. Use JSON `null`
  for an absent role. Headings supply context and cannot stand in for these roles.
- `recovered` uses distinct one-based indices into `essential`. Each `extra`
  item has `at` (block ID) and `why` (the extra operation).
- Each concealed gap has `concept`, `evidence` (block IDs), `why`, `remedy`
  and a boolean `central`. Use an empty array when no gap was found.

## Extraction and limits

Use one `<article id="story">` with stable paragraph IDs, for example
`<p id="b" data-claim="loan">…</p>`. Separate multiple claim IDs with spaces.
The tool falls back to article, main, body or fragment. Untagged blocks use
positional IDs such as `@2` when an ID is absent. Supply a review `mapping`
such as `{"@2":["loan"]}` for every block without claim tags. The combined
claim IDs must match the plan. A [three-page plan](WORKFLOWS.md) specifies required claims and reading objectives for each role. Every claim ID must be in `claims`. Select one story if several roots compete.

Navigation, footers, sidebars, optional details, figures, tables outside technical readings, code listings,
hidden elements, common controls, duplicate math annotations and grade panels
are outside the reading. Put reports outside the story. Mark residual extras
with `data-prose-ignore`. Inspect the extracted text against the actual page,
especially on older pages. Static HTML parsing cannot see stylesheet rules,
scripted changes, images or the meaning of a formula. Review essential
non-prose material separately.

`page_sha256` covers the ordered extracted blocks, including headings, IDs,
claim tags and whitespace-normalized text. This allows updating a separate
grade panel without invalidating the reading. The other hashes cover each
entire parsed JSON object. All use SHA-256 of UTF-8 JSON with sorted keys,
unescaped Unicode and no separator spaces. A page change requires a fresh
reading. Changing any input requires renewed review. The hashes detect stale
pairings. They cannot authenticate a reader, guarantee independence, detect
dishonest ratings or prove semantic equivalence. Keep originals for comparison.
