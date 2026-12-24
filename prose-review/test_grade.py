"""Run with python -B prose-review/test_grade.py from the repository root."""

from contextlib import redirect_stderr, redirect_stdout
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
TECHNICAL = PAGE.replace("<main>", '<main data-page="specification">').replace(
    '<p id="c"', """<h2>Available copies</h2>
<div class="eq"><div class="dm" id="count" data-claim="stock">N<sub>free</sub> = 1 − N<sub>out</sub></div></div>
<table><tr id="initial" data-claim="stock"><th>At opening</th><td>1 copy</td></tr>
<tr id="later" data-claim="stock"><th>After lending</th><td>0 copies</td></tr></table>
""" + '<p id="c"')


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

    def test_legacy_summary_digest(self):
        expected = "6179a9de831b03f0a2ad69a0a54c8c496ae27e5db0b87f80b9e5c53abbce92ad"
        self.assertEqual(self.result()["page_sha256"], expected)
        marked = PAGE.replace("<main>", '<main data-page="summary">')
        self.assertEqual(self.result(marked)["page_sha256"], expected)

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


class ReadingPlans(unittest.TestCase):
    def setUp(self):
        self.plan, self.blind, self.review = inputs(TECHNICAL)
        self.plan["readings"] = {
            "summary": dict(purpose="Explain taking turns.", essential=["One copy."]),
            "specification": dict(purpose=self.plan.pop("purpose"), essential=self.plan.pop("essential")),
            "derivation": dict(purpose="Compute availability.", essential=["Subtract loans."])}
        self.plan["claims"]["stock"] = "A loan reduces availability by one."
        self.plan["required"] = dict(summary=["loan"], specification=["stock"], derivation=["stock"])
        self.review["plan_sha256"] = digest(self.plan)
        self.set_role("specification")

    def set_role(self, role):
        self.blind["role"] = self.review["role"] = role
        self.review["blind_sha256"] = digest(self.blind)

    def result(self, html=TECHNICAL, role=None):
        return grade(html, self.plan, self.blind, self.review, role)

    def test_role_selects_essential_steps_and_claims(self):
        result = self.result()
        self.assertEqual((result["role"], result["total"]), ("specification", 100))
        self.assertEqual([b["tag"] for b in result["blocks"]],
                         ["h1", "p", "p", "h2", "div", "tr", "tr", "p"])
        self.assertEqual(result["blocks"][-2]["text"], "After lending | 0 copies")
        self.assertEqual(result["plan_sha256"], digest(self.plan))
        page = TECHNICAL.replace("specification", "derivation")
        self.set_role("derivation")
        self.assertIsNone(self.result(page)["total"])
        self.review["effort"]["recovered"] = [1]
        self.assertEqual(self.result(page)["total"], 100)
        self.review["checks"]["essay"].update(evidence=["a", "count", "c"], explain="count")
        self.review["checks"]["deletion"]["remove"] = ["later"]
        self.assertEqual(self.result(page)["total"], 99)
        self.review["checks"]["essay"].update(evidence=["a", "@4", "c"], explain="@4")
        self.assertIsNone(self.result(page)["total"])

    def test_frozen_plan_and_visible_content(self):
        for old, new in [("1 −", "2 −"), ("0 copies", "2 copies"), ("At opening", "At noon"),
                         ('id="count"', ''), ('data-claim="stock"', ''), ('id="initial"', '')]:
            with self.subTest(old=old):
                self.assertIsNone(self.result(TECHNICAL.replace(old, new))["total"])
        self.plan["readings"]["summary"]["purpose"] = "Different purpose."
        self.assertIn("plan_sha256", str(self.result()["errors"]))

    def test_missing_or_cross_page_records(self):
        for name in ("blind", "review"):
            for value in (None, "summary"):
                self.set_role("specification")
                record = getattr(self, name)
                if value:
                    record["role"] = value
                else:
                    del record["role"]
                self.review["blind_sha256"] = digest(self.blind)
                self.assertIn("role", str(self.result()["errors"]))
        self.set_role("specification")
        self.assertIsNone(self.result(role="derivation")["total"])
        del self.plan["readings"]["specification"]
        self.review["plan_sha256"] = digest(self.plan)
        self.assertIsNone(self.result()["total"])

    def test_summary_bundle_uses_its_own_steps(self):
        self.set_role("summary")
        self.review["effort"]["recovered"] = [1]
        self.blind["page_sha256"] = self.review["page_sha256"] = grade(PAGE)["page_sha256"]
        self.review["blind_sha256"] = digest(self.blind)
        self.assertEqual(self.result(PAGE)["total"], 100)
        self.plan["required"]["summary"] = ["stock"]
        self.review["plan_sha256"] = digest(self.plan)
        self.assertIn("Missing claims", str(self.result(PAGE)["errors"]))

    def test_technical_structure(self):
        formula = '<div class="dm" id="last" data-claim="stock">N = 1</div>'
        for old, new, expected in [('id="story"', "", "story"), ('<p id="a"', formula+'<p id="a"', "prose"),
                                   ('</article>', formula+'</article>', "prose"),
                                   ('id="initial"', "", "data-claim"), ('id="count"', "", "data-claim")]:
            self.assertIn(expected, str(grade(TECHNICAL.replace(old, new))["errors"]))

    def test_independent_from_author(self):
        self.plan["author"] = "Team Writer"
        self.review["plan_sha256"] = digest(self.plan)
        for record, key in [(self.blind, "reader"), (self.review, "reviewer")]:
            record[key] = " team  WRITER "
            self.review["blind_sha256"] = digest(self.blind)
            self.assertIn("independent", str(self.result()["errors"]))
            record[key] = "fresh reader"

    def test_reading_cli(self):
        args = ["grade.py", "page", "--reading", "--role", "specification"]
        page = TECHNICAL.replace("</h2>", "</h2><div hidden>Hint</div><aside>Notes</aside>")
        with patch.object(sys, "argv", args), patch("pathlib.Path.read_text", side_effect=[page]):
            with redirect_stdout(StringIO()) as out:
                self.assertEqual(main(), 0)
        self.assertEqual(out.getvalue().strip().split("\n\n"), [
            "Borrow a book", "How can two readers share a single copy?",
            "The desk lends the book to one reader at a time. A return frees it for the next reader.",
            "Available copies", "N_(free) = 1 − N_(out)", "At opening | 1 copy",
            "After lending | 0 copies", "Both can borrow it if they take turns."])
        args[-1] = "derivation"
        with patch.object(sys, "argv", args), patch("pathlib.Path.read_text", side_effect=[page]):
            with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()):
                self.assertEqual(main(), 2)
                self.assertEqual(out.getvalue(), "")


if __name__ == "__main__":
    unittest.main()
