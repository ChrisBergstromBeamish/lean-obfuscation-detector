"""Bind three reader pages to a pinned claim list and an independent prose review."""
import argparse
import hashlib
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

ROLES = ("summary", "specification", "derivation")
CHECKS = {"essay": ("Opening, explanation and conclusion", 20),
          "purpose": ("One clear answer", 10), "understanding": ("Explanation and limits", 20),
          "drift": ("Staying on the question", 20), "efficiency": ("Cognitive efficiency", 10),
          "transfer": ("Applying the result", 10), "deletion": ("Economy", 10)}
START = "<!-- begin prose report -->"
END = "<!-- end prose report -->"
ANCHORS = {"summary": ["story", "use", "example", "premises", "limits"],
           "specification": ["validation", "premises", "inputs", "equations", "conditions",
                             "results", "example", "limits"],
           "derivation": ["premises", "argument", "limits", "lean-proof-chain"]}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def load(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def replace_report(text, result=""):
    require(text.count(START) == text.count(END) == 1, "Need one prose report slot")
    before, tail = text.split(START)
    _, after = tail.split(END)
    return before + START + result + END + after


class Anchors(HTMLParser):
    def __init__(self, path):
        super().__init__()
        self.ids = set()
        self.feed(path.read_text(encoding="utf-8-sig"))
        self.close()

    def handle_starttag(self, tag, attrs):
        self.ids.update(v for k, v in attrs if k == "id" and v)


class Page(HTMLParser):
    """Audit authored content within main. The common header and sidebar have separate owners."""
    def __init__(self, text):
        super().__init__()
        self.inside = self.story = self.main_count = 0
        self.ids, self.claims, self.story_claims = set(), set(), set()
        self.links, self.headings, self.validation = [], [], []
        self.in_link = self.in_heading = False
        self.title = self.role = ""
        self.in_title = False
        self.feed(text)
        self.close()
        require(self.main_count == 1 and not self.inside, "Expected one complete main element")

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "main":
            self.main_count += 1
            self.inside = True
            self.role = a.get("data-page", "")
        if not self.inside:
            return
        key = a.get("id", "")
        if key:
            require(key not in self.ids, "Duplicate id " + key)
            self.ids.add(key)
        if tag == "article" and key == "story":
            self.story = True
        ids = set(a.get("data-claim", "").split())
        self.claims.update(ids)
        if self.story and tag == "p":
            require(key and ids, "Every story paragraph needs an id and a data-claim")
            self.story_claims.update(ids)
        if tag == "h2":
            self.headings.append([key, ""])
            self.in_heading = True
        if tag == "a":
            self.links.append(a.get("href", ""))
            if self.headings and self.headings[-1][0] == "validation":
                self.in_link = True
                self.validation.append([self.links[-1], ""])

    def handle_data(self, data):
        if self.in_link:
            self.validation[-1][1] += data
        if self.in_heading:
            self.headings[-1][1] += data
        if self.in_title:
            self.title += data

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag == "main":
            self.inside = False
        elif tag == "article":
            self.story = False
        elif tag == "a":
            self.in_link = False
        elif tag == "h2":
            self.in_heading = False


def paths_for(plan, folder):
    require(set(plan["pages"]) == set(ROLES), "Register all three page roles")
    require(len(set(plan["pages"].values())) == 3, "Page paths must be distinct")
    for f in plan["pages"].values():
        require(re.fullmatch(r"[a-zA-Z0-9_.-]+\.html", f), "Use sibling HTML files")
    return {role: folder / plan["pages"][role] for role in ROLES}


def check_sources(plan, root):
    owner = plan["repository"]
    rev = plan["revision"]
    require(re.fullmatch(r"[\w.-]+/[\w.-]+", owner) and re.fullmatch("[0-9a-f]{40}", rev),
            "Pin owner/repository and the full proof commit")
    require(set(plan["claims"]) == set(plan["evidence"]) != set(), "Missing or unused evidence")
    base = "https://github.com/" + owner + "/blob/" + rev + "/"
    files = {}
    for name, row in plan["evidence"].items():
        path = row["file"]
        require(re.fullmatch(r"[\w./-]+", path) and not path.startswith("/") and
                ".." not in path.split("/"), "Invalid source path")
        require(row["kind"] in ("definition", "premise", "theorem", "consequence", "limit"),
                "Classify " + name)
        if row["kind"] == "theorem":
            require(path.endswith(".lean") and "theorem " in row["match"], "Identify theorem " + name)
        if path not in files:
            proc = subprocess.run(["git", "-C", str(root), "show", rev + ":" + path],
                                  capture_output=True)
            require(proc.returncode == 0, "Fetch the pinned proof revision or correct " + path)
            files[path] = proc.stdout.decode("utf-8-sig")
        require(row["match"].strip() and files[path].count(row["match"]) == 1,
                "Verify unique source quotation for " + name)
    return base


def verify(plan, folder, root):
    paths = paths_for(plan, folder)
    base = check_sources(plan, root)
    pages, hashes = {}, {}
    for role, path in paths.items():
        text = path.read_text(encoding="utf-8-sig")
        if role == "summary":
            text = replace_report(text)
        hashes[role] = hashlib.sha256(text.encode()).hexdigest()
        page = pages[role] = Page(text)
        require(page.role == role, "Mismatched page role in " + path.name)
        require(page.title.strip() and not re.search(r"\b(?:TODO|FIXME|TBD)\b|To be written", text, re.I),
                "Title or unresolved placeholder in " + path.name)
        require(not set(ANCHORS[role]) - page.ids, role + " missing " + str(set(ANCHORS[role]) - page.ids))
        require(not page.claims - plan["claims"].keys(), "Unmapped claim on " + role)
        needed = set(plan["required"][role])
        require(needed and needed <= (page.story_claims if role == "summary" else page.claims),
                "Required claim missing in " + role)
        for other in ROLES:
            if other != role:
                require(any(l.split("#")[0] == paths[other].name for l in page.links),
                        "Missing cross-link from " + role + " to " + other)
    spec = pages["specification"]
    require("specification" in spec.title.lower() and
            spec.headings[:2] == [["validation", "1. Validation"], ["premises", "2. Premises"]]
            and all(v.startswith(str(i) + ". ") for i, (_, v) in enumerate(spec.headings, 1)),
            "Follow the numbered specification template")
    deriv = paths["derivation"].name
    require(spec.validation == [[deriv, "Derivation"], [deriv + "#lean-proof-chain", "Lean proof chain"]],
            "Validation must link to the derivation and its proof map")
    anchors = {}
    for role, page in pages.items():
        for link in page.links:
            target = urlsplit(link)
            require(link and (not target.scheme or target.scheme == "https"), "Invalid link " + link)
            if target.netloc:
                if link.startswith("https://github.com/" + plan["repository"] + "/blob/"):
                    require(link.startswith(base), "Unpinned proof link " + link)
                    item = unquote(link[len(base):].split("#")[0])
                    require(re.fullmatch(r"[\w./-]+", item) and ".." not in item.split("/"),
                            "Invalid source link " + link)
                    require(subprocess.run(["git", "-C", str(root), "cat-file", "-e",
                                            plan["revision"] + ":" + item],
                                           capture_output=True).returncode == 0, "Bad proof target " + item)
                continue
            p = paths[role] if not target.path else folder / unquote(target.path)
            require(p.is_file(), "Missing target " + link)
            if target.fragment:
                if p not in anchors:
                    anchors[p] = Anchors(p).ids
                require(unquote(target.fragment) in anchors[p], "Missing anchor " + link)
    for key, data in plan["evidence"].items():
        require(key in pages["derivation"].claims, "Missing derivation claim " + key)
        require(any(a.split("#")[0] == base + data["file"] for a in pages["derivation"].links),
                "Link the evidence for " + key)
    for link in plan["reader_links"]:
        require(link in pages["summary"].links, "Missing proof or premise link " + link)
    return paths, hashes


def render(g, review, blind, plan):
    esc = lambda x: html.escape(str(x))
    nums = review["effort"]
    steps, recovered = len(plan["essential"]), len(nums["recovered"])
    effort = steps + len(nums["extra"])
    rows = []
    for key, (name, weight) in CHECKS.items():
        check = review["checks"].get(key, nums)
        evidence = " ".join(f'<a href="#{esc(ref)}">{esc(ref)}</a>' for ref in check.get("evidence", []))
        rows.append(f'<tr><th scope="row">{name}</th><td>{g["scores"][key]}/{weight}</td>'
                    f'<td>{esc(check["why"])} {evidence}</td></tr>')
    body = "\n".join(rows)
    flags = "".join("<li>" + esc(i["concept"]) + ". " + esc(i["why"]) + " " +
                    esc(i["remedy"]) + "</li>" for i in review["gaps"])
    gaps = "<ul>" + flags + "</ul>" if flags else "<p>No concealed reasoning gaps found in the main story.</p>"
    extra = "".join(f'<li><a href="#{esc(x["at"])}">{esc(x["at"])}</a> · {esc(x["why"])}</li>'
                    for x in nums["extra"])
    extra = "<ul>" + extra + "</ul>" if extra else ""
    reasoning = "".join("<li>" + esc(step) + "</li>" for step in plan["essential"])
    return f'''
<details id="prose-review" class="audit" data-review="{esc(g['review_sha256'])}">
<summary>AI Slop grade · {g["total"]}/100 · Read the review</summary>
<p>100 is best. This editorial score covers the main story. The mathematical checks are separate.</p>
<p><strong>What the reader understood</strong> · {esc(blind["purpose"])}</p>
<p><strong>Independent reading</strong> · {esc(blind["explanation"])}</p>
<table class="obj"><thead><tr><th>Test</th><th>Score</th><th>Reason and passage</th></tr></thead><tbody>
{body}
</tbody></table>
<p><strong>Reasoning the story needs</strong></p><ol>{reasoning}</ol>
<p>The reader recovered {recovered} of {steps} steps. Estimated load is {effort} steps including {len(nums["extra"])} extra demands. The ratio is {recovered}/{effort}. These are editorial estimates.</p>{extra}
<p><strong>Can a reader use it?</strong> {esc(blind["transfer_question"])} {esc(blind["transfer_answer"])}</p>
<p><strong>Shortest explanation</strong> · {esc(review["shortest_explanation"])}</p>
{gaps}
<p class="review">Review by {esc(review["reviewer"])} · Blind reading by {esc(blind["reader"])} · <a href="{plan["slug"]}-blind.json">Original reading</a> · <a href="{plan["slug"]}-review.json">Review data</a> · <a href="{plan["slug"]}-plan.json">Claims and sources</a></p>
</details>
'''


class GuideLinks(HTMLParser):
    """Find a specific report even when many articles share the guide."""
    def __init__(self, path):
        super().__init__()
        self.links = []
        self.inside = False
        self.feed(path.read_text(encoding="utf-8-sig"))
        self.close()

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.links.append([dict(attrs).get("href") or "", ""])
            self.inside = True

    def handle_endtag(self, tag):
        if tag == "a":
            self.inside = False

    def handle_data(self, data):
        if self.inside:
            self.links[-1][1] += data


def check_guide(guide, paths, score):
    destinations = set()
    reports = []
    for href, label in GuideLinks(guide).links:
        url = urlsplit(href)
        if url.netloc or url.scheme or not url.path:
            continue
        dest = (guide.parent / unquote(url.path)).resolve()
        if dest == paths["summary"].resolve() and url.fragment == "prose-review":
            reports.append(label)
        if not url.fragment:
            destinations.add(dest)
    for path in paths.values():
        require(path.resolve() in destinations, "Guide missing link to " + path.name)
    require(reports and all(re.findall(r"(?<![0-9])([0-9]+)/100(?![0-9])", label) == [str(score)]
                            for label in reports), "Missing or stale grade on section guide")


def run(args):
    path = args.plan.resolve()
    plan, folder = load(path), path.parent
    slug = plan["slug"]
    require(re.fullmatch(r"[a-z0-9-]+", slug) and path.name == slug + "-plan.json",
            "Use <slug>-plan.json for each bundle")
    paths, hashes = verify(plan, folder, args.proof_root)
    print("Sources and pages checked. Fingerprints exclude only the generated review slot.")
    print(json.dumps(hashes, indent=2))
    if args.action == "inspect":
        return
    blind = folder / (slug + "-blind.json")
    review = folder / (slug + "-review.json")
    data = load(review)
    require(data["page_versions"] == hashes, "Page content changed. Renew the affected review.")
    cli = [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).with_name("grade.py")),
           str(paths["summary"]), "--plan", str(path), "--blind", str(blind), "--review", str(review), "--json"]
    result = subprocess.run(cli, encoding="utf8", capture_output=True)
    if result.returncode:
        print(result.stdout or result.stderr, file=sys.stderr)
        raise ValueError("Prose review incomplete or revisions requested")
    grade = json.loads(result.stdout)
    require(grade["status"] == "recommend" and grade["total"] >= 90 and not grade["blockers"],
            "Prose needs review")
    text = paths["summary"].read_text(encoding="utf-8-sig")
    output = replace_report(text, render(grade, data, load(blind), plan))
    if text != output:
        require(args.action == "report", "Generate the current review with the report command")
        paths["summary"].write_text(output, encoding="utf-8", newline="\n")
    if args.guide:
        check_guide(args.guide, paths, grade["total"])
        print("Guide links and grade checked.")
    print(f'{slug} · {grade["total"]}/100 · 3 pages checked · {len(plan["claims"])} source mappings')
    print("Ready for editorial review. Confirm the proof build and external links before release.")


def main():
    if sys.argv[1:2] == ["start"]:
        return subprocess.call([sys.executable, "-I", "-B", "-X", "utf8",
                                str(Path(__file__).with_name("scaffold.py")), *sys.argv[2:]])
    parser = argparse.ArgumentParser(description=__doc__,
                                     epilog="To create a page set, run publish.py start --help.")
    parser.add_argument("--guide", type=Path, help="Also verify section links and grade with check")
    parser.add_argument("action", choices=("inspect", "report", "check"))
    parser.add_argument("plan", type=Path, help="Reviewed <slug>-plan.json in the page directory")
    parser.add_argument("--proof-root", required=True, type=Path, help="Local clone containing the pinned commit")
    args = parser.parse_args()
    if args.guide and args.action != "check":
        parser.error("Use --guide with check")
    try:
        run(args)
    except (ValueError, OSError, KeyError, TypeError, IndexError) as ex:
        print(f"Review stopped. {ex}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
