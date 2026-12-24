"""Run with python -B prose-review/test_grade.py from the repository root."""

from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import sys
import unittest
from unittest.mock import patch

from grade import digest, grade, main

PAGE = """<main><p>Boilerplate</p><article id="story">
<h1>Borrow a book</h1>
<p id="a" data-claim="loan">How can two readers share a single copy?</p>
<p id="b" data-claim="loan">The desk lends the book to one reader at a time.
A return frees it for the next reader.</p>
<p id="c" data-claim="loan">Both can borrow it if they take turns.</p>
</article><p>Grade panel</p></main>"""
PLAN = dict(author="writer", purpose="Explain how one copy serves two readers.",
            claims={"loan": "The readers take turns."},
            essential=["One borrower holds the copy.", "A return frees the copy."])


def inputs(page=PAGE):
    """Complete synthetic records. The CLI computes scores, never the reader."""
    page_hash = grade(page)["page_sha256"]
    blind = dict(page_sha256=page_hash, reader="fresh reader",
                 purpose="Explain sharing one copy.",
                 explanation="I can borrow the shared copy after its current borrower returns it.",
                 transfer_question="Can a third reader take it home before either returns it?",
                 transfer_answer="No. The current borrower still has the only copy.")
    checks = dict(
        essay=dict(points=20, evidence=["a", "b", "c"], why="Taking turns answers how.",
                   promise="a", explain="b", **{"return": "c"}),
        purpose=dict(points=10, evidence=["a"], why="The reader names the shared-copy problem."),
        understanding=dict(points=20, evidence=["b"], why="The reader identifies what frees it."),
        drift=dict(points=20, evidence=["b"], why="Keeps the single-copy constraint."),
        transfer=dict(points=10, evidence=["b"], why="Correctly denies a third simultaneous loan."),
        deletion=dict(points=10, evidence=["b"], remove=[], why="Omission loses the return step."))
    review = dict(page_sha256=page_hash, plan_sha256=digest(PLAN), blind_sha256=digest(blind),
                  reviewer="fresh reader", shortest_explanation="Return the copy so another can borrow it.",
                  gaps=[], checks=checks, effort=dict(recovered=[1, 2], extra=[],
                                                      why="Both necessary links are explicit."))
    return deepcopy(PLAN), blind, review


class Review(unittest.TestCase):
    def setUp(self):
        self.plan, self.blind, self.review = inputs()

    def result(self, page=PAGE):
        return grade(page, self.plan, self.blind, self.review)

    def test_complete_and_threshold(self):
        r = self.result()
        self.assertEqual((r["total"], r["status"]), (100, "recommend"))
        self.review["checks"]["transfer"]["points"] = 0
        self.assertEqual(self.result()["status"], "recommend")
        self.review["checks"]["purpose"]["points"] = 9
        self.assertEqual(self.result()["status"], "revise")

    def test_unmarked_and_unscored(self):
        page = PAGE.replace(' data-claim="loan"', '').replace('id="a"', '')
        result = grade(page)
        self.assertIsNone(result["total"])
        self.assertEqual(result["blocks"][1]["id"], "@2")
        plan, blind, review = inputs(page)
        self.assertIsNone(grade(page, plan, blind, review)["total"])
        review["mapping"] = {key: ["loan"] for key in ["@2", "b", "c"]}
        review["checks"]["essay"].update(evidence=["@2", "b", "c"], promise="@2")
        review["checks"]["purpose"]["evidence"] = ["@2"]
        self.assertEqual(grade(page, plan, blind, review)["total"], 100)

    def test_extras_do_not_move_grade(self):
        extra = """<nav>links</nav><details open><p>Notes</p></details>
            <p hidden>Answer</p><aside>Index</aside><span style="display: none">Hidden</span>
            <div aria-hidden="true">Copy</div><div data-grade-report>Score</div>
            <p data-prose-ignore>Exercise answer</p><div class="top">Back</div>
            <script>doSomething()</script><p class="meta">Metadata</p>"""
        changed = PAGE.replace("</h1>", "</h1>"+extra).replace("Grade panel", "Grade 1/100")
        self.assertEqual(self.result(changed)["total"], 100)

    def test_inline_math_once(self):
        m = '<math><semantics><mi>x</mi><annotation>x</annotation></semantics></math>'
        page = '<p>Read '+m+'<span class="katex-html">x</span></p>'
        self.assertEqual(grade(page)["blocks"][0]["text"].count("x"), 1)
        self.assertNotEqual(grade(page)["page_sha256"], grade(page.replace("x", "y"))["page_sha256"])

    def test_changed_story_plan_blind_or_digest(self):
        for page in (PAGE.replace("can", "cannot"), PAGE.replace("a book", "two books"),
                     PAGE.replace("loan", "other"), PAGE.replace('id="a"', 'id="b"')):
            self.assertIsNone(self.result(page)["total"])
        for source, field in [(self.plan, "purpose"), (self.blind, "transfer_answer"),
                              (self.review, "plan_sha256"), (self.review, "page_sha256"),
                              (self.review, "blind_sha256")]:
            old = source[field]
            source[field] = "changed"
            self.assertIsNone(self.result()["total"])
            source[field] = old

    def test_publication_manifest(self):
        self.plan["claims"]["reference"] = "A technical claim for other pages."
        self.review["plan_sha256"] = digest(self.plan)
        self.assertIsNone(self.result()["total"])
        self.plan["required"] = {"summary": ["loan"]}
        self.review["plan_sha256"] = digest(self.plan)
        self.assertEqual(self.result()["total"], 100)
        self.plan["required"] = {"summary": ["unknown"]}
        self.review["plan_sha256"] = digest(self.plan)
        self.assertIsNone(self.result()["total"])

    def test_false_perfect_scores_and_locations(self):
        for k, v in [("points", True), ("points", 21), ("points", -1),
                     ("evidence", []), ("evidence", ["missing"]), ("why", "  ")]:
            r = deepcopy(self.review)
            r["checks"]["essay"][k] = v
            self.assertIsNone(grade(PAGE, self.plan, self.blind, r)["total"])
        self.review["reviewer"] = self.plan["author"]
        self.assertIsNone(self.result()["total"])

    def test_missing_return_and_central_gap(self):
        self.review["checks"]["essay"]["return"] = None
        self.assertEqual(self.result()["scores"]["essay"], 0)
        self.assertTrue(self.result()["blockers"])
        self.review["checks"]["essay"]["return"] = "c"
        gap = dict(concept="availability", central=True, evidence=["b"],
                   why="Reader cannot tell when another loan begins.")
        self.review["gaps"] = [gap]
        self.assertIsNone(self.result()["total"])
        gap["remedy"] = "Name the event that makes the copy available."
        self.assertEqual(self.result()["status"], "revise")
        self.assertGreaterEqual(self.result()["total"], 90)

    def test_effort_and_deletion(self):
        effort = self.review["effort"]
        effort["extra"] = [{"at": "a", "why": "Reader had to reconstruct the order."}]
        self.assertEqual(self.result()["scores"]["efficiency"], 6)
        self.review["checks"]["deletion"]["remove"] = ["b"]
        self.assertLess(self.result()["scores"]["deletion"], 10)
        effort["recovered"] = [1]
        self.assertEqual(self.result()["status"], "revise")
        effort["recovered"] = [1, 1]
        self.assertIsNone(self.result()["total"])

    def test_automatic_findings(self):
        sentence = "Clearly one copy can serve both readers."
        r = grade(f"<p>{sentence}</p><p>{sentence}</p>")
        self.assertTrue(any("repeats" in line for line in r["diagnostics"]))
        self.assertTrue(any("Clearly" in line for line in r["diagnostics"]))

    def test_cli(self):
        args = ["grade.py", "page", "--plan", "p", "--blind", "b", "--review", "r", "--json"]
        for value, expected in [(20, 0), (4, 1), (True, 2)]:
            self.review["checks"]["essay"]["points"] = value
            files = [PAGE] + [json.dumps(x) for x in (self.plan, self.blind, self.review)]
            with patch.object(sys, "argv", args), patch("pathlib.Path.read_text", side_effect=files):
                with redirect_stdout(StringIO()) as out:
                    self.assertEqual(main(), expected)
                self.assertEqual(json.loads(out.getvalue())["total"] is None, expected == 2)


if __name__ == "__main__":
    unittest.main()
