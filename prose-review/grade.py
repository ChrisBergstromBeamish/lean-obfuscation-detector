"""Review the visible essay against a frozen plan and an independent reading."""

import argparse
from collections import Counter
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

WEIGHTS = dict(essay=20, purpose=10, understanding=20, drift=20, efficiency=10,
               transfer=10, deletion=10)
ROLES = ("summary", "specification", "derivation")
HEADINGS = set("h1 h2 h3 h4 h5 h6".split())
BLOCKS = HEADINGS | set("p li dt dd blockquote div section main article body header".split())
OMIT = set("""head nav aside footer details summary script noscript style template
    button form select dialog pre table figure svg canvas annotation annotation-xml
    mjx-assistive-mml""".split())
CHROME = set("""nav navigation toc contents breadcrumb breadcrumbs sidebar meta
    byline footnotes references endnotes appendix optional grade-panel grade-report
    prose-grade prose-review review-panel katex-html sr-only visually-hidden
    ymg-footlinks ymg-mast shortcuts geo-route geo-panel demo lab refs
    sources byline eyebrow controls mast readout button-group""".split())
VOID = set("area base br col embed hr img input link meta param source track wbr".split())


def digest(value):
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
                      allow_nan=False)
    return sha256(data.encode("utf8")).hexdigest()


def skip(tag, attrs, technical=False):
    labels = set((attrs.get("class", "") + " " + attrs.get("id", "")).lower().split())
    excluded_divs = {"top", "tag"} if technical else {"eq", "top", "tag"}
    if tag == "div" and set(attrs.get("class", "").split()) & excluded_divs:
        return True
    return ((tag in OMIT and not (technical and tag == "table")) or labels & CHROME or "hidden" in attrs
            or "data-prose-ignore" in attrs or "data-grade-report" in attrs
            or attrs.get("role") in {"navigation", "contentinfo", "complementary"}
            or attrs.get("aria-hidden", "").lower() == "true"
            or re.search(r"(display\s*:\s*none|visibility\s*:\s*hidden)\b",
                         attrs.get("style", ""), re.I))


class Narrative(HTMLParser):
    """Keep the most specific visible scope. Also handle unmarked fragments."""

    def __init__(self):
        super().__init__()
        self.stack = [("", False, 0, ("text", "", []))]
        self.rank = 0
        self.runs = []
        self.scopes = Counter()
        self.role = "summary"
        self.errors = []
        self.cells = 0

    def handle_starttag(self, tag, pairs):
        attrs = {k: v or "" for k, v in pairs}
        _, hidden, rank, block = self.stack[-1]
        technical = self.role in ("specification", "derivation") and rank == 4
        hidden = hidden or bool(skip(tag, attrs, technical))
        if not hidden:
            if tag == "main" and "data-page" in attrs:
                self.role = attrs["data-page"]
                if self.role not in ROLES:
                    self.errors.append("Unknown main data-page role.")
            key = attrs.get("id", "")
            level = 4 if tag == "article" and key == "story" else {
                "article": 3, "main": 2, "body": 1}.get(tag, 0)
            if level:
                self.scopes[level] += 1
            rank = max(rank, level)
            self.rank = max(self.rank, rank)
            formula = tag == "div" and "dm" in attrs.get("class", "").split()
            if technical and (tag == "tr" or formula):
                block = (tag, key, attrs.get("data-claim", "").split())
                if not key.strip() or not block[2]:
                    kind = "formula" if formula else "table row"
                    self.errors.append(f"Each visible {kind} needs its own id and data-claim.")
                self.cells = 0
            elif technical and block[0] == "tr":
                if tag in ("th", "td"):
                    if self.cells:
                        self.handle_data(" | ")
                    self.cells += 1
            elif tag in BLOCKS:
                block = (tag, key, attrs.get("data-claim", "").split())
            if technical and tag in ("sub", "sup"):
                self.handle_data("_(" if tag == "sub" else "^(")
            elif tag == "br":
                self.handle_data(" ⏎ " if technical else " ")
        if tag not in VOID:
            self.stack.append((tag, hidden, rank, block))
            if tag == "math":
                self.handle_data(" ⟦")
            elif tag in ("msup", "msub", "msubsup", "mfrac", "msqrt", "mroot"):
                self.handle_data(" " + tag + "(")
            elif tag in ("mi", "mo", "mn", "mtext"):
                self.handle_data(" ")

    def handle_endtag(self, tag):
        if tag in ("sub", "sup") and self.role in ("specification", "derivation") and self.stack[-1][2] == 4:
            self.handle_data(")")
        if tag == "math":
            self.handle_data("⟧ ")
        elif tag in ("msup", "msub", "msubsup", "mfrac", "msqrt", "mroot"):
            self.handle_data(")")
        for index in range(len(self.stack) - 1, 0, -1):
            if self.stack[index][0] == tag:
                del self.stack[index:]
                return

    def handle_data(self, data):
        _, hidden, rank, block = self.stack[-1]
        if hidden:
            return
        if not self.runs or self.runs[-1][1] is not block:
            self.runs.append((rank, block, []))
        self.runs[-1][2].append(data)

    def extract(self, html, role=None):
        self.feed(html)
        self.close()
        blocks = []
        for rank, (tag, key, claims), parts in self.runs:
            text = " ".join("".join(parts).split())
            if rank != self.rank or not text:
                continue
            blocks.append(dict(tag=tag, id=key or f"@{len(blocks)+1}", claims=claims,
                               text=text))
        if role is not None and role != self.role:
            self.errors.append(f"Expected role {role}, found {self.role}.")
        if self.role in ("specification", "derivation"):
            if not self.scopes[4]:
                self.errors.append('A technical page needs <article id="story">.')
            body = [b for b in blocks if b["tag"] not in HEADINGS]
            if body and (body[0]["tag"] != "p" or body[-1]["tag"] != "p"):
                self.errors.append("A technical essay must open and close with prose paragraphs.")
        return blocks


def words(text):
    return re.findall(r"\b\w+(?:[-'’]\w+)*\b", text.casefold())


def diagnose(body):
    """Prompts for a reviewer. No word count or keyword awards semantic credit."""
    if len(body) < 3:
        yield "Check the promise, explanation and return. Fewer than three prose blocks."
    if any(not b["claims"] for b in body):
        yield "Unmapped prose. Check each passage against the plan or provide a review mapping."
    seen = {}
    for b in body:
        key, text = b["id"], b["text"]
        if len(words(text)) > 110:
            yield f"{key} has over 110 words. Identify each step and try a paragraph break."
        match = re.search(r"\b(clearly|obviously|trivially|it follows|simply|by definition)\b",
                          text, re.I)
        if match:
            yield f"{key} uses ‘{match[0]}’. Check that the reader can reconstruct this step."
        for sentence in re.split(r"(?<=[.?!])\s+", text):
            tokens = tuple(words(sentence))
            if len(tokens) > 35:
                yield f"{key} has a {len(tokens)}-word sentence. Try stating the link first."
            if len(tokens) >= 6 and tokens in seen:
                yield f"{key} repeats a sentence from {seen[tokens]}. Test deleting one copy."
            seen[tokens] = key
    if len(body) > 1:
        start, end = (set(w for w in words(body[i]["text"]) if len(w) >= 5)
                      for i in (0, -1))
        if not start.intersection(end):
            yield "Opening and close share no long words. Check that the close answers the promise."


def require(condition, message):
    if not condition:
        raise ValueError(message)


def strings(record, *names):
    for name in names:
        require(isinstance(record, dict) and isinstance(record.get(name), str)
                and record[name].strip(), f"Expected nonempty text for {name}.")


def items(record, name):
    value = record.get(name)
    require(isinstance(value, list), f"Expected an array for {name}.")
    return value


def references(record, ids, name="evidence"):
    seq = items(record, name)
    require(seq or name == "remove", f"Missing {name}. Cite a prose block.")
    require(all(isinstance(s, str) and s in ids for s in seq),
            f"Unknown prose block in {name}: {seq}")
    require(len(set(seq)) == len(seq), f"Repeated block in {name}.")
    return seq


def reading_for(plan, role):
    if "readings" not in plan:
        return plan
    readings = plan["readings"]
    require(isinstance(readings, dict) and isinstance(readings.get(role), dict),
            f"Supply a reading plan for {role}.")
    return readings[role]


def plan_inputs(plan, role="summary"):
    strings(plan, "author")
    reading = reading_for(plan, role)
    strings(reading, "purpose")
    claims = plan.get("claims")
    require(isinstance(claims, dict) and claims, "Plan needs a claims object.")
    for name in claims:
        require(re.fullmatch(r"\S+", name), "Use single-token claim IDs.")
        strings(claims, name)
    steps = items(reading, "essential")
    require(steps and all(isinstance(s, str) and s.strip() for s in steps),
            "List essential reasoning steps before reviewing.")
    require(len({" ".join(s.casefold().split()) for s in steps}) == len(steps),
            "Repeated essential step. Count it only once.")
    groups = plan.get("required", {})
    require(isinstance(groups, dict), "Expected a required object.")
    required = groups.get(role, None if "readings" in plan else list(claims))
    require(isinstance(required, list) and required and
            all(isinstance(c, str) and c in claims for c in required),
            f"List valid claim IDs in required.{role}.")
    return set(required)


def compare_claims(body, claims, required, mapping):
    require(isinstance(mapping, dict), "Expected mapping from prose IDs to claim IDs.")
    unmarked = {b["id"] for b in body if not b["claims"]}
    require(set(mapping) == unmarked, f"Map exactly the untagged blocks: {sorted(unmarked)}.")
    used = set()
    for b in body:
        labels = b["claims"] or mapping[b["id"]]
        require(isinstance(labels, list) and labels and all(isinstance(c, str) for c in labels),
                f"List the claims for {b['id']}.")
        used.update(labels)
    require(required <= used <= set(claims), f"Plan mismatch. Missing {sorted(required-used)}, "
            f"unexpected {sorted(used-set(claims))}.")


def score(report, body, plan, blind, review, required):
    ids = [b["id"] for b in body]
    claims, steps = plan["claims"], reading_for(plan, report["role"])["essential"]
    strings(review, "reviewer", "shortest_explanation")
    for role in (blind["reader"], review["reviewer"]):
        require(role.casefold().split() != plan["author"].casefold().split(),
                "Use a reader and reviewer independent of the author.")
    for field in ("page_sha256", "blind_sha256", "plan_sha256"):
        require(review.get(field) == report[field], f"Review has missing or stale {field}.")
    compare_claims(body, claims, required, review.get("mapping", {}))

    checks = review.get("checks")
    require(isinstance(checks, dict), "Supply the review checks.")
    scores = {}
    for name, maximum in WEIGHTS.items():
        if name == "efficiency":
            continue
        check = checks.get(name)
        require(isinstance(check, dict), f"Missing check for {name}.")
        strings(check, "why")
        references(check, ids)
        points = check.get("points")
        require(type(points) is int and 0 <= points <= maximum,
                f"{name} needs an integer from 0 to {maximum}.")
        scores[name] = points

    blockers = []
    essay = checks["essay"]
    for role, eligible in (("promise", ids[:1]), ("explain", ids[1:-1]), ("return", ids[-1:])):
        require(role in essay, f"Identify the essay {role} or use null if absent.")
        ref = essay[role]
        if ref is None:
            blockers.append(f"Missing essay {role}.")
        else:
            require(ref in eligible and ref in essay["evidence"],
                    f"Check the location and evidence for the essay {role}.")
    if blockers:
        scores["essay"] = 0

    gaps = items(review, "gaps")
    for gap in gaps:
        strings(gap, "concept", "why", "remedy")
        references(gap, ids)
        require(type(gap.get("central")) is bool, "Mark each concealed gap central true or false.")
        if gap["central"]:
            blockers.append(f"Concealed central gap in {gap['concept']}.")
    if gaps:
        scores["understanding"] = min(scores["understanding"], WEIGHTS["understanding"] - 1)
    cuts = references(checks["deletion"], ids, "remove")
    if cuts:
        scores["deletion"] = min(scores["deletion"], WEIGHTS["deletion"] - 1)

    effort = review.get("effort")
    strings(effort, "why")
    extra = items(effort, "extra")
    for cost in extra:
        strings(cost, "at", "why")
        require(cost["at"] in ids, f"Unknown effort location {cost['at']}.")
    recovered = items(effort, "recovered")
    require(all(type(i) is int and 1 <= i <= len(steps) for i in recovered)
            and len(set(recovered)) == len(recovered),
            "Use distinct one-based essential step numbers in recovered.")
    missed = sorted(set(range(1, len(steps)+1)) - set(recovered))
    if missed:
        blockers.append(f"Blind reader missed essential steps {missed}.")
    cost = len(steps) + len(extra)
    scores["efficiency"] = 10 * len(recovered) // cost
    total = sum(scores.values())
    report.update(total=total, scores=scores, blockers=blockers, gaps=gaps, checks=checks,
                  effort=effort, ratio=len(recovered)/cost, reviewer=review["reviewer"],
                  reader=blind["reader"], shortest_explanation=review["shortest_explanation"],
                  status="recommend" if total >= 90 and not blockers else "revise")


def grade(html, plan=None, blind=None, review=None, role=None):
    parser = Narrative()
    blocks = parser.extract(html, role)
    role = parser.role
    body = [b for b in blocks if b["tag"] not in HEADINGS]
    report = dict(status="incomplete", total=None, scores={}, blockers=[],
                  errors=parser.errors, role=role,
                  diagnostics=list(diagnose(body)), blocks=blocks, page_sha256=digest(blocks),
                  plan_sha256=digest(plan) if plan is not None else None,
                  blind_sha256=digest(blind) if blind is not None else None,
                  review_sha256=digest(review) if review is not None else None,
                  gaps=[], shortest_explanation=None)
    errors = report["errors"]
    if not body:
        errors.append("No visible narrative found.")
    if parser.scopes[parser.rank] > 1:
        errors.append("Multiple narrative roots. Select one using article#story.")
    duplicates = [k for k, count in Counter(b["id"] for b in blocks).items() if count > 1]
    if duplicates:
        errors.append(f"Duplicate narrative block IDs: {duplicates}.")
    for name, obj in (("plan", plan), ("blind", blind), ("review", review)):
        if not isinstance(obj, dict):
            errors.append(f"Supply --{name} as a JSON object.")
    try:
        if isinstance(plan, dict):
            required = plan_inputs(plan, role)
            if "readings" in plan:
                for name, record in (("blind", blind), ("review", review)):
                    if isinstance(record, dict) and record.get("role") != role:
                        errors.append(f"Expected {name} role {role}.")
            claims = plan["claims"]
            used = {name for b in body for name in b["claims"]}
            if used - set(claims):
                errors.append(f"Unexpected claims: {sorted(used-set(claims))}.")
            if required - used and all(b["claims"] for b in body):
                errors.append(f"Missing claims: {sorted(required-used)}.")
        if isinstance(blind, dict):
            strings(blind, "reader", "purpose", "explanation", "transfer_question", "transfer_answer")
            require(blind.get("page_sha256") == report["page_sha256"],
                    "Blind reading is for a different page.")
        if not errors:
            score(report, body, plan, blind, review, required)
    except ValueError as error:
        errors.append(str(error))
    return report


def unique_object(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate JSON keys. Keep one value per key.")
    return result


def render(report):
    print(report["status"].upper(), f"{report['total']}/100" if report["total"] is not None
          else "(unscored)", "— prose only")
    for key in ("page_sha256", "plan_sha256", "blind_sha256", "review_sha256"):
        if report.get(key):
            print(key, report[key])
    for field in ("errors", "blockers", "diagnostics"):
        for message in report.get(field, []):
            print(field.upper(), message)
    for key, maximum in WEIGHTS.items():
        if key not in report.get("scores", {}):
            continue
        check = report["effort"] if key == "efficiency" else report["checks"][key]
        print(key, f"{report['scores'][key]}/{maximum}", *check.get("evidence", []), check["why"])
    if report.get("shortest_explanation"):
        print("Shortest honest explanation —", report["shortest_explanation"])
        print("Deletion candidates", report["checks"]["deletion"]["remove"])
        for item in report["effort"]["extra"]:
            print("Extra effort", item["at"], item["why"])
    for gap in report.get("gaps", []):
        print("Gap", gap["concept"], *gap["evidence"], gap["why"], "Remedy", gap["remedy"])


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("page", type=Path)
    for name in ("plan", "blind", "review"):
        cli.add_argument("--"+name, type=Path)
    cli.add_argument("--role", choices=ROLES, help="verify the page's declared role")
    output = cli.add_mutually_exclusive_group()
    output.add_argument("--json", action="store_true", help="include the extracted blocks and digests")
    output.add_argument("--reading", action="store_true", help="print only the essay for a blind reader")
    args = cli.parse_args()
    try:
        html = args.page.read_text(encoding="utf-8-sig")
        if args.reading:
            parser = Narrative()
            blocks = parser.extract(html, args.role)
            if parser.errors or parser.scopes[parser.rank] > 1 or not blocks:
                raise ValueError("Cannot extract a single reading for this page and role.")
            print("\n\n".join(b["text"].replace(" ⏎ ", "\n") for b in blocks))
            return 0
        records = [json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_object)
                   if path else None for path in (args.plan, args.blind, args.review)]
        report = grade(html, *records, role=args.role)
    except (OSError, ValueError) as error:
        if args.reading:
            print(error, file=sys.stderr)
            return 2
        report = dict(status="incomplete", total=None, scores={}, errors=[str(error)])
    if args.json:
        print(json.dumps(report, indent=2, allow_nan=False))
    else:
        render(report)
    return {"recommend": 0, "revise": 1, "incomplete": 2}[report["status"]]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
