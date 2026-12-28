"""Bind three reader pages to a pinned claim list and an independent review for each page."""
import argparse
import hashlib
import io
import zipfile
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
    require(text.index(START) < text.index(END), "Reversed report slot")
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
    """Audit each independent article and catch inherited site material."""
    def __init__(self, text):
        super().__init__()
        self.inside = self.story = self.main_count = 0
        self.review_slot = self.found_story = False
        self.ids, self.claims, self.story_claims = set(), set(), set()
        self.links, self.headings, self.validation = [], [], []
        self.in_link = self.in_heading = False
        self.title = self.role = ""
        self.in_title = self.in_body = False
        self.feed(text)
        self.close()
        require(self.main_count == 1 and not self.inside, "Expected one complete main element")

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "body":
            self.in_body = True
        if tag == "base" or (tag == "link" and "href" in a) or "src" in a or "srcset" in a:
            raise ValueError("Use self-contained article assets and relative sibling links")
        if tag == "title":
            self.in_title = True
        if tag == "main":
            self.main_count += 1
            self.inside = True
            self.role = a.get("data-page", "")
        if not self.inside:
            require(not self.in_body or tag == "body", "Remove inherited material outside main")
            return
        key = a.get("id", "")
        if key:
            require(key not in self.ids, "Duplicate id " + key)
            self.ids.add(key)
        if tag == "article" and key == "story":
            self.story = self.found_story = True
        if self.role in ("specification", "derivation") and not self.story:
            reference = self.headings and self.headings[-1][0] == "lean-proof-chain"
            if not reference and (tag in ("p", "table", "math") or
                                  (tag == "div" and "dm" in a.get("class", "").split())):
                raise ValueError("Keep the complete technical explanation inside the story")
        ids = set(a.get("data-claim", "").split())
        self.claims.update(ids)
        if self.story and (tag in ("p", "tr", "li") or (tag == "div" and "dm" in a.get("class", "").split())):
            require(key and ids, "Every paragraph, formula, item and table row in the reading needs an id and a data-claim")
            self.story_claims.update(ids)
        if tag == "h2":
            self.headings.append([key, ""])
            self.in_heading = True
        if tag == "a":
            self.links.append(a.get("href", ""))
            if self.headings and self.headings[-1][0] == "validation":
                self.in_link = True
                self.validation.append([self.links[-1], ""])

    def handle_comment(self, data):
        if data.strip() == "begin prose report":
            self.review_slot = self.inside and not self.story

    def handle_data(self, data):
        if self.in_body and not self.inside:
            require(not data.strip(), "Remove inherited material outside main")
        if self.in_link:
            self.validation[-1][1] += data
        if self.in_heading:
            self.headings[-1][1] += data
        if self.in_title:
            self.title += data

    def handle_endtag(self, tag):
        if tag == "body":
            self.in_body = False
        elif tag == "title":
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
    require(len({f.casefold() for f in plan["pages"].values()}) == 3, "Page paths must be distinct")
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
    readings = plan.get("readings")
    require(isinstance(readings, dict) and set(readings) == set(ROLES),
            "Give every page a purpose and essential steps in readings. A summary alone cannot pass.")
    for name, item in readings.items():
        require(isinstance(item, dict) and isinstance(item.get("purpose"), str)
                and item["purpose"].strip() and isinstance(item.get("essential"), list)
                and item["essential"] and all(isinstance(x, str) and x.strip() for x in item["essential"]),
                "Incomplete reading plan for " + name)
    base = check_sources(plan, root)
    pages, hashes = {}, {}
    for role, path in paths.items():
        text = path.read_text(encoding="utf-8-sig")
        text = replace_report(text)
        hashes[role] = hashlib.sha256(text.encode()).hexdigest()
        page = pages[role] = Page(text)
        require(page.found_story and not page.story and page.review_slot,
                "Place the report outside the complete story and inside main on " + role)
        require(page.role == role, "Mismatched page role in " + path.name)
        require(page.title.strip() and not re.search(r"\b(?:TODO|FIXME|TBD)\b|To be written", text, re.I),
                "Title or unresolved placeholder in " + path.name)
        require(not set(ANCHORS[role]) - page.ids, role + " missing " + str(set(ANCHORS[role]) - page.ids))
        require(not page.claims - plan["claims"].keys(), "Unmapped claim on " + role)
        needed = set(plan["required"][role])
        require(needed and needed <= page.story_claims,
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
    anchors, checked = {}, set()
    for role, page in pages.items():
        for link in page.links:
            target = urlsplit(link)
            require(link and (not target.scheme or target.scheme == "https"), "Invalid link " + link)
            if target.netloc:
                require(target.scheme == "https", "Use explicit HTTPS references")
                require(link.startswith("https://github.com/" + plan["repository"] + "/blob/")
                        or link in plan["reader_links"] or link in plan.get("references", []),
                        "Unlisted external reference " + link)
                if link.startswith("https://github.com/" + plan["repository"] + "/blob/"):
                    require(link.startswith(base), "Unpinned proof link " + link)
                    item = unquote(link[len(base):].split("#")[0])
                    require(re.fullmatch(r"[\w./-]+", item) and ".." not in item.split("/"),
                            "Invalid source link " + link)
                    if item in checked:
                        continue
                    checked.add(item)
                    require(subprocess.run(["git", "-C", str(root), "cat-file", "-e",
                                            plan["revision"] + ":" + item],
                                           capture_output=True).returncode == 0, "Bad proof target " + item)
                continue
            require(not target.scheme and (not target.path or target.path in plan["pages"].values()),
                    "Missing target in requested articles " + link)
            p = paths[role] if not target.path else folder / target.path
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
        for role, page in pages.items():
            require(link in page.links, "Missing proof or premise link on " + role + " · " + link)
    return paths, hashes


def effort_summary(recovered, steps, extra):
    unit = "step" if steps == 1 else "steps"
    added = "1 extra step" if extra == 1 else f"{extra} extra steps" if extra else "no extra steps"
    return (f"The reader recovered {recovered} of {steps} essential {unit}. "
            f"The reviewer counted {added}. "
            f"The ratio of steps recovered to estimated total effort is {recovered}/{steps + extra}.")


def render(g, review, blind, plan, role, stem, *, portable=False):
    reading = plan["readings"][role]
    label = dict(summary="summary", specification="numerical specification", derivation="derivation")[role]
    esc = lambda x: html.escape(str(x))
    records = "" if portable else (
        f' · <a href="{esc(stem)}-blind.json">Original reading</a>'
        f' · <a href="{esc(stem)}-review.json">Review data</a>'
        f' · <a href="{plan["slug"]}-plan.json">Claims and sources</a>')
    nums = review["effort"]
    steps, recovered = len(reading["essential"]), len(nums["recovered"])
    rows = []
    for key, (name, weight) in CHECKS.items():
        check = review["checks"].get(key, nums)
        evidence = " ".join(f'<a href="#{esc(ref)}">{esc(ref)}</a>' for ref in check.get("evidence", []))
        rows.append(f'<tr><th scope="row">{name}</th><td>{g["scores"][key]}/{weight}</td>'
                    f'<td>{esc(check["why"])} {evidence}</td></tr>')
    body = "\n".join(rows)
    flags = "".join("<li>" + esc(i["concept"]) + ". " + esc(i["why"]) + " " +
                    esc(i["remedy"]) + "</li>" for i in review["gaps"])
    gaps = "<ul>" + flags + "</ul>" if flags else "<p>The reviewer found no concealed reasoning gaps in this reading.</p>"
    extra = "".join(f'<li><a href="#{esc(x["at"])}">{esc(x["at"])}</a> · {esc(x["why"])}</li>'
                    for x in nums["extra"])
    extra = "<ul>" + extra + "</ul>" if extra else ""
    reasoning = "".join("<li>" + esc(step) + "</li>" for step in reading["essential"])
    return f'''
<details id="prose-review" class="audit" data-review="{esc(g['review_sha256'])}">
<summary id="open-review" class="review-trigger" title="Read the review">AI Slop grade · {g["total"]}/100</summary>
<p>100 is best. This editorial score covers the {label}’s explanation. The mathematical checks are separate.</p>
<p><strong>Question</strong> · {esc(reading["purpose"])}</p>
<p><strong>What the reader understood</strong> · {esc(blind["purpose"])}</p>
<p><strong>Independent reading</strong> · {esc(blind["explanation"])}</p>
<table class="obj"><thead><tr><th>Test</th><th>Score</th><th>Reason and passage</th></tr></thead><tbody>
{body}
</tbody></table>
<p><strong>Reasoning the reader needs</strong></p><ol>{reasoning}</ol>
<p>{effort_summary(recovered, steps, len(nums["extra"]))}</p>{extra}
<p><strong>Can a reader use it?</strong> {esc(blind["transfer_question"])} {esc(blind["transfer_answer"])}</p>
<p><strong>Shortest explanation</strong> · {esc(review["shortest_explanation"])}</p>
{gaps}
<p class="review">Review by {esc(review["reviewer"])} · Blind reading by {esc(blind["reader"])}{records}</p>
</details>
''' + REVIEW_POPUP


# Keep the report readable as native details without JavaScript or dialog support.
REVIEW_POPUP = '''
<script>
(function(){
  const report = document.getElementById('prose-review');
  const summary = report.querySelector('summary');
  const dialog = document.createElement('dialog');
  let open = () => { report.open = true; };
  if (typeof dialog.showModal === 'function') {
    const trigger = document.createElement('button');
    trigger.type = 'button';
    trigger.id = summary.id;
    trigger.className = summary.className;
    trigger.textContent = summary.textContent;
    trigger.title = summary.title;
    trigger.setAttribute('aria-haspopup', 'dialog');
    trigger.setAttribute('aria-controls', report.id);
    dialog.id = report.id;
    dialog.className = report.className;
    dialog.dataset.review = report.dataset.review;
    dialog.setAttribute('aria-label', trigger.textContent + ' · Prose review');
    const close = document.createElement('button');
    close.type = 'button';
    close.textContent = 'Close review';
    close.autofocus = true;
    close.addEventListener('click', () => dialog.close());
    dialog.addEventListener('click', e => {
      if (e.target.closest('a[href^="#"]')) dialog.close();
    });
    summary.remove();
    dialog.append(close, ...report.children);
    report.replaceWith(trigger);
    trigger.closest('main').append(dialog);
    open = () => { if (!dialog.open) dialog.showModal(); };
    trigger.addEventListener('click', open);
  }
  function revealReport(){
    if (location.hash === '#prose-review') open();
  }
  revealReport();
  window.addEventListener('hashchange', revealReport);
})();
</script>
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


def check_guide(guide, paths, scores):
    destinations = set()
    reports = {role: [] for role in paths}
    by_path = {page.resolve(): role for role, page in paths.items()}
    for href, label in GuideLinks(guide).links:
        url = urlsplit(href)
        if url.netloc or url.scheme or not url.path:
            continue
        dest = (guide.parent / unquote(url.path)).resolve()
        if dest in by_path and url.fragment == "prose-review":
            reports[by_path[dest]].append(label)
        if not url.fragment:
            destinations.add(dest)
    for role, path in paths.items():
        require(path.resolve() in destinations, "Guide missing link to " + path.name)
        require(reports[role] and all(re.findall(r"(?<![0-9])([0-9]+)/100(?![0-9])", label)
                                      == [str(scores[role])] for label in reports[role]),
                "Missing or stale grade on section guide for " + role)


def reviewed_page(role, page, version, plan, plan_path, articles=None):
    stem = page.stem
    blind = page.with_name(stem + "-blind.json")
    review = page.with_name(stem + "-review.json")
    data = load(review)
    require(data["page_versions"] == {role: version},
            "Page content changed. Renew the affected review.")
    cli = [sys.executable, "-I", "-B", "-X", "utf8", str(Path(__file__).with_name("grade.py")),
           str(page), "--plan", str(plan_path), "--blind", str(blind), "--review", str(review), "--json"]
    result = subprocess.run(cli, encoding="utf8", capture_output=True)
    if not result.stdout:
        raise ValueError("Grader failed. " + result.stderr.strip())
    grade = json.loads(result.stdout)
    why = grade.get("errors", []) + grade.get("blockers", [])
    total = grade.get("total")
    require(result.returncode == 0 and grade["status"] == "recommend" and total >= 90 and not why,
            "Prose review incomplete or revisions requested. " +
            (" ".join(why) or f"Score {total}/100 falls below 90. See the detailed grade."))
    require(grade["role"] == role, "Grader selected a different page")
    text = page.read_text(encoding="utf-8-sig")
    reading = load(blind)
    output = replace_report(text, render(grade, data, reading, plan, role, stem))
    if articles is not None:
        report = render(grade, data, reading, plan, role, stem, portable=True)
        articles[page.name] = replace_report(text, report)
    return total, output if text != output else None


def write_archive(dest, articles):
    """Write only the checked articles, never a directory listing or a generated index."""
    require(dest.suffix.lower() == ".zip", "Choose a new .zip file")
    require(not dest.exists(), "Archive destination already exists")
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, text in articles.items():
            archive.writestr(name, text)
    with zipfile.ZipFile(buffer) as archive:
        require(archive.testzip() is None and archive.namelist() == list(articles),
                "Unexpected archive contents")
    with dest.open("xb") as output:
        output.write(buffer.getvalue())


def run(args):
    path = args.plan.resolve()
    plan, folder = load(path), path.parent
    slug = plan["slug"]
    require(re.fullmatch(r"[a-z0-9-]+", slug) and path.name == slug + "-plan.json",
            "Use <slug>-plan.json for each bundle")
    paths, hashes = verify(plan, folder, args.proof_root)
    print("Sources and pages checked. Fingerprints exclude only the generated review slots.")
    print(json.dumps(hashes, indent=2))
    if args.action == "inspect":
        return
    # Validate the entire set before updating any displayed score.
    scores, pending, failures = {}, {}, []
    articles = {} if args.action == "pack" else None
    for role, page in paths.items():
        try:
            score, result = reviewed_page(role, page, hashes[role], plan, path, articles)
            scores[role] = score
            if result is not None:
                require(args.action == "report", "Generate the current review with the report command")
                pending[page] = result
        except (ValueError, OSError, KeyError, TypeError, IndexError) as ex:
            failures.append(f"{role} · {ex}")
    require(not failures, "\n".join(failures))
    if args.action == "pack":
        require(set(articles) == set(plan["pages"].values()), "Missing article")
        write_archive(args.output, articles)
        print("Packaged " + ", ".join(articles))
    if args.guide:
        check_guide(args.guide, paths, scores)
        print("Guide links and grades checked.")
    for page, content in pending.items():
        page.write_text(content, encoding="utf-8", newline="\n")
    print(" · ".join(f"{role} {scores[role]}/100" for role in ROLES))
    print(f'{slug} · 3 pages checked · {len(plan["claims"])} source mappings')
    print("Editorial checks passed. Confirm the proof build and external links before release.")


def main():
    if sys.argv[1:2] == ["start"]:
        return subprocess.call([sys.executable, "-I", "-B", "-X", "utf8",
                                str(Path(__file__).with_name("scaffold.py")), *sys.argv[2:]])
    parser = argparse.ArgumentParser(description=__doc__,
                                     epilog="To create a page set, run publish.py start --help.")
    parser.add_argument("--guide", type=Path, help="Also verify section links and grade with check")
    parser.add_argument("--output", type=Path, help="New ZIP containing only the articles listed in the plan")
    parser.add_argument("action", choices=("inspect", "report", "check", "pack"))
    parser.add_argument("plan", type=Path, help="Reviewed <slug>-plan.json in the page directory")
    parser.add_argument("--proof-root", required=True, type=Path, help="Local clone containing the pinned commit")
    args = parser.parse_args()
    if (args.action == "pack") != (args.output is not None):
        parser.error("Supply --output FILE.zip only with pack")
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
