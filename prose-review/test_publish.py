"""Exercise the release workflow offline. Only the two read-only Git calls are simulated."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import re
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import zipfile
from unittest.mock import patch

import publish
import scaffold
from grade import digest
from test_grade import PAGE, inputs

TEMPLATE = """<html><head><title>Template</title><meta name="description" content="Example">
</head><body><main>Old content</main><footer>Library</footer></body></html>"""
NAV = """<html><body><nav><li aria-current="page"><span class="n">1</span><span class="t">Index</span></li>
</nav><main>Old article</main></body></html>"""
REV = "a" * 40
URL = "https://github.com/example/library/blob/" + REV + "/loans.txt"
SOURCE = "One copy can be on loan to one reader at a time."
RUN = subprocess.run


class Publication(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.template = self.folder / "template.html"
        self.nav = self.folder / "index.html"
        self.template.write_text(TEMPLATE, encoding="utf8")
        self.nav.write_text(NAV, encoding="utf8")
        self.plan_path = self.folder / "loan-plan.json"
        self.summary = self.folder / "loan.html"
        self.spec = self.folder / "loan-specification.html"
        self.derivation = self.folder / "loan-derivation.html"
        self.addCleanup(self.start_git_mock().stop)

    def start_git_mock(self):
        def local(cmd, **kwargs):
            if cmd[0] != "git":
                return RUN(cmd, **kwargs)  # run the actual grade.py CLI
            self.assertEqual(cmd[1:3], ["-C", str(self.folder)])
            self.assertIn(cmd[3:-1], [["show"], ["cat-file", "-e"]])
            exists = cmd[-1] == REV + ":loans.txt"
            return subprocess.CompletedProcess(cmd, 0 if exists else 1,
                                               SOURCE.encode() if exists else b"", b"")
        mock = patch("publish.subprocess.run", side_effect=local)
        mock.start()
        return mock

    def start(self):
        scaffold.start(self.folder, "loan", "Books & loans", "Library")

    def command(self, action, error=None):
        args = ["publish.py", action, str(self.plan_path), "--proof-root", str(self.folder)]
        if action == "pack":
            args += ["--output", str(self.folder / "articles.zip")]
        out, err = StringIO(), StringIO()
        with patch.object(sys, "argv", args), redirect_stdout(out), redirect_stderr(err):
            code = publish.main()
        self.assertEqual(code, 1 if error else 0, err.getvalue())
        if error:
            self.assertIn(error, err.getvalue())
        return out.getvalue()

    def edit(self, path, before, after):
        text = path.read_text(encoding="utf8")
        self.assertIn(before, text)
        path.write_text(text.replace(before, after), encoding="utf8", newline="\n")

    def fixture(self):
        self.start()
        plan = publish.load(self.plan_path)
        full, blind, review = inputs()
        purpose, essential = full.pop("purpose"), full.pop("essential")
        plan["readings"] = {r: dict(purpose=purpose + " " + r, essential=essential)
                            for r in plan["pages"]}
        plan.update(full, repository="example/library", revision=REV,
                    required={r: ["loan"] for r in plan["pages"]},
                    evidence={"loan": dict(kind="premise", file="loans.txt", match=SOURCE)},
                    reader_links=[URL])
        self.plan_path.write_text(json.dumps(plan), encoding="utf8")
        for role, name in plan["pages"].items():
            path = self.folder / name
            text = path.read_text(encoding="utf8")
            before, rest = text.split('<article id="story">')
            story, after = rest.split("</article>")
            middle = re.sub(r"<p .*?</p>", "", story)
            body = PAGE[PAGE.index('<p id="a"'):PAGE.index("</article>")]
            body = body.replace('<p id="b"', middle + '<p id="b"').replace("desk", role + " desk")
            text = before + '<article id="story">' + body + "</article>" + after
            text = text.replace("RESULT", "loan").replace("TODO", "The borrower returns the book.")
            text = text.replace("</main>", f'<a href="{URL}">Loan terms</a></main>')
            path.write_text(text, encoding="utf8", newline="\n")
        paths, hashes = publish.verify(plan, self.folder, self.folder)
        self.assertEqual(paths["summary"], self.summary)
        self.review_path = self.folder / "loan-review.json"
        for role, path in paths.items():
            _, blind, review = inputs(path.read_text(encoding="utf8"))
            blind.update(role=role)
            review.update(role=role, plan_sha256=digest(plan), blind_sha256=digest(blind),
                          page_versions={role: hashes[role]})
            review["shortest_explanation"] += " <test> & check."
            path.with_name(path.stem + "-review.json").write_text(json.dumps(review), encoding="utf8")
            path.with_name(path.stem + "-blind.json").write_text(json.dumps(blind), encoding="utf8")

    def test_scaffold_preserves_inputs_and_connects_pages(self):
        self.start()
        self.assertEqual(self.template.read_text(encoding="utf8"), TEMPLATE)
        self.assertEqual(self.nav.read_text(encoding="utf8"), NAV)
        for role, file in publish.load(self.plan_path)["pages"].items():
            text = (self.folder / file).read_text(encoding="utf8")
            self.assertEqual(publish.Page(text).role, role)
            self.assertIn("Books &amp; loans", text)
            self.assertNotIn('index.html', text)
            self.assertNotIn('Old article', text)
            self.assertNotIn('<footer>', text)
            self.assertNotIn('content="Example"', text)
            self.assertNotIn('aria-current="page"', text)
            self.assertNotIn("Old content", text)
            self.assertIn("TODO", text)
        self.assertIn("1. Validation", self.spec.read_text(encoding="utf8"))
        self.assertIn(publish.START + publish.END, self.summary.read_text(encoding="utf8"))

    def test_reader_toolbar_is_ordered_and_links_to_real_sections(self):
        self.fixture()
        self.command("report")
        for path in (self.summary, self.spec, self.derivation):
            text = path.read_text(encoding="utf8")
            bar = text.split('<nav class="toplinks"', 1)[1].split("</nav>", 1)[0]
            links = re.findall(r'<a href="([^"]+)">([^<]+)</a>', bar.split(publish.START)[0])
            home = "" if path == self.summary else self.summary.name
            proof = "" if path == self.derivation else self.derivation.name
            self.assertEqual(links, [(proof + "#lean-proof-chain", "Lean proof chain"),
                                     (home + "#download", "Download and test"),
                                     (home + "#reading", "Related proofs")])
            self.assertIn("margin-inline-start:auto", text)
            self.assertIn("text-align:right", text)
            self.assertEqual(text.count("AI Slop grade · 100/100"), 1)
            self.assertIn('<details id="prose-review"', bar)
            self.assertIn('<summary id="open-review" class="review-trigger"', bar)
            self.assertIn("dialog.showModal()", bar)
        self.edit(self.summary, 'id="download"', 'id="removed"')
        self.command("inspect", "Missing anchor")

    def test_no_overwrite_or_partial_scaffold(self):
        self.plan_path.write_text("handwritten", encoding="utf8")
        with self.assertRaisesRegex(ValueError, "already exists"):
            self.start()
        self.assertEqual(self.plan_path.read_text(encoding="utf8"), "handwritten")
        self.assertFalse(any(p.exists() for p in (self.summary, self.derivation, self.spec)))

    def test_report_and_read_only_check(self):
        self.fixture()
        before = self.summary.read_text(encoding="utf8")
        self.assertIn("summary", self.command("inspect"))
        self.command("check", "Generate the current review")
        self.assertEqual(self.summary.read_text(encoding="utf8"), before)
        self.command("report")
        after = self.summary.read_text(encoding="utf8")
        self.assertEqual(publish.replace_report(after), before)
        self.assertIn("&lt;test&gt; &amp; check.", after)
        self.assertIn("100/100", self.command("check"))
        self.command("report")
        self.assertEqual(self.summary.read_text(encoding="utf8"), after)
        self.edit(self.summary, "100/100", "50/100")
        self.command("check", "Generate the current review")
        self.assertIn("50/100", self.summary.read_text(encoding="utf8"))

    def test_content_drift_in_each_role(self):
        self.fixture()
        for path in (self.summary, self.spec, self.derivation):
            with self.subTest(page=path.name):
                original = path.read_bytes()
                self.edit(path, "returns the book", "keeps the book")
                self.command("report", "Page content changed")
                path.write_bytes(original)

    def test_invalid_links_and_claims(self):
        self.fixture()
        cases = [
            (self.spec, "loan-derivation.html#lean-proof-chain", "loan-derivation.html#x", "Validation"),
            (self.summary, URL, URL.replace(REV, "main"), "Unpinned proof link"),
            (self.derivation, URL, URL + ".missing", "Bad proof target"),
            (self.summary, URL, "missing.html", "Missing target"),
            (self.derivation, URL, "loan.html#missing", "Missing anchor"),
            (self.summary, 'data-claim="loan"', 'data-claim="other"', "Unmapped claim"),
            (self.summary, 'id="b"', 'id="a"', "Duplicate id"),
            (self.plan_path, SOURCE, "No such rule", "Verify unique source quotation"),
        ]
        for path, before, after, error in cases:
            with self.subTest(case=error):
                original = path.read_bytes()
                self.edit(path, before, after)
                self.command("inspect", error)
                path.write_bytes(original)

    def test_rejected_review_cannot_replace_report(self):
        self.fixture()
        self.command("report")
        current = self.summary.read_bytes()
        review = publish.load(self.review_path)
        review["checks"]["drift"]["points"] = 0
        self.review_path.write_text(json.dumps(review), encoding="utf8")
        self.command("report", "Prose review incomplete")
        self.assertEqual(self.summary.read_bytes(), current)

    def test_data_attribute_is_not_an_anchor(self):
        self.fixture()
        self.edit(self.summary, "</main>", '<div data-id="orphan"></div></main>')
        self.edit(self.derivation, "</main>", '<a href="loan.html#orphan">Read</a></main>')
        self.command("inspect", "Missing anchor")

    def test_start_in_empty_directory(self):
        new = self.folder / "fresh"
        scaffold.start(new, "rain", "Rain")
        self.assertEqual({p.name for p in new.iterdir()},
                         {"rain.html", "rain-specification.html", "rain-derivation.html", "rain-plan.json"})

    def test_legacy_material_fails_even_when_the_old_page_exists(self):
        self.fixture()
        original = self.summary.read_bytes()
        for tag, insert, error in [
                ("<body>", "<nav>Legacy menu</nav>", "outside main"),
                ("</main>", "<footer>All articles</footer>", "outside main"),
                ("<h1>", '<a href="index.html">Previously required</a>', "Missing target"),
                ("<h1>", '<a href="https://example.org/archive">History</a>', "Unlisted external"),
                ("<head>", '<link rel="stylesheet" href="site.css">', "self-contained")]:
            with self.subTest(insert=insert):
                self.edit(self.summary, tag, tag + insert)
                self.command("inspect", error)
                self.summary.write_bytes(original)

    def test_pack_has_no_unrequested_files_or_local_data_links(self):
        self.fixture()
        self.command("report")
        (self.folder / "loan-older.html").write_text("Archive", encoding="utf8")
        self.command("pack")
        dest = self.folder / "articles.zip"
        with zipfile.ZipFile(dest) as bundle:
            self.assertIsNone(bundle.testzip())
            self.assertEqual(bundle.namelist(), ["loan.html", "loan-specification.html", "loan-derivation.html"])
            for name in bundle.namelist():
                text = bundle.read(name).decode("utf8")
                self.assertNotIn(".json", text)
                self.assertNotIn("index.html", text)
                self.assertIn("100/100", text)
                self.assertIn("Independent reading", text)
                self.assertEqual(publish.replace_report(text), publish.replace_report(
                    (self.folder / name).read_text(encoding="utf8")))
        self.command("pack", "already exists")

    def test_pack_stops_on_stale_review(self):
        self.fixture()
        self.command("report")
        self.edit(self.spec, "100/100", "80/100")
        self.command("pack", "Generate the current review")
        self.assertFalse((self.folder / "articles.zip").exists())

    def test_guide_verifies_each_article_and_its_current_grade(self):
        self.fixture()
        pages = publish.paths_for(publish.load(self.plan_path), self.folder)
        links = "".join(f'<a href="{p.name}">Read</a>' for p in pages.values())
        scores = dict(summary=94, specification=95, derivation=96)
        label = "".join(f'<a href="{p.name}#prose-review">Report · {scores[r]}/100</a>'
                        for r, p in pages.items())
        self.nav.write_text(links + label, encoding="utf8")
        publish.check_guide(self.nav, pages, scores)
        with self.assertRaisesRegex(ValueError, "stale grade"):
            publish.check_guide(self.nav, pages, dict(scores, derivation=6))
        self.nav.write_text(links + label.replace("loan.html", "other.html"), encoding="utf8")
        with self.assertRaisesRegex(ValueError, "stale grade"):
            publish.check_guide(self.nav, pages, scores)
        self.nav.write_text(links.replace("loan-derivation.html", "other.html") + label, encoding="utf8")
        with self.assertRaisesRegex(ValueError, "Guide missing link"):
            publish.check_guide(self.nav, pages, scores)

    def test_three_readings(self):
        self.fixture()
        src = self.folder / "loan-blind.json"
        dest = self.folder / "loan-derivation-blind.json"
        dest.write_bytes(src.read_bytes())
        self.command("report", "derivation")
        for path in (self.summary, self.spec, self.derivation):
            self.assertNotIn("Read the review", path.read_text(encoding="utf8"))

    def test_no_partial_reports_if_one_score_fails(self):
        self.fixture()
        path = self.folder / "loan-specification-review.json"
        obj = publish.load(path)
        obj["checks"]["drift"]["points"] = 2
        path.write_text(json.dumps(obj), encoding="utf8")
        self.command("report", "specification")
        self.assertIn(publish.START + publish.END, self.summary.read_text(encoding="utf8"))

    def test_summary_only_plan_cannot_approve_other_pages(self):
        self.fixture()
        obj = publish.load(self.plan_path)
        del obj["readings"]["derivation"]
        self.plan_path.write_text(json.dumps(obj), encoding="utf8")
        self.command("report", "every page")

    def test_individual_reports_and_stale_technical_grade(self):
        self.fixture()
        self.command("report")
        for page in (self.summary, self.derivation, self.spec):
            text = page.read_text(encoding="utf8")
            self.assertIn('href="' + page.stem + '-blind.json"', text)
            self.assertIn('href="' + page.stem + '-review.json"', text)
        self.edit(self.spec, "100/100", "98/100")
        self.command("check", "specification")

    def test_effort_summary(self):
        one = publish.effort_summary(1, 1, 1)
        self.assertIn("1 of 1 essential step.", one)
        self.assertIn("1 extra step.", one)
        self.assertIn("1/2.", one)
        self.assertIn("no extra steps.", publish.effort_summary(5, 5, 0))
        two = publish.effort_summary(3, 4, 2)
        self.assertIn("2 extra steps.", two)
        self.assertIn("3/6.", two)

    def test_no_detached_technical_explanation(self):
        self.fixture()
        self.edit(self.spec, "</article>", '</article><div class="dm">Unsupported equation</div>')
        self.command("inspect", "complete technical explanation")

    def test_duplicate_report_slot_rejected(self):
        self.fixture()
        self.edit(self.summary, publish.START, publish.START + publish.END + publish.START)
        self.command("inspect", "Need one prose report slot")


if __name__ == "__main__":
    unittest.main()
