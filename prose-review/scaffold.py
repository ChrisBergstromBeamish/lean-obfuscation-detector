"""Start a self-contained set of articles without importing another page."""
import argparse
from html import escape
import json
from pathlib import Path
import re

STYLE = """
<style>
:root{color-scheme:light;--ink:#172b2a;--teal:#075e58;--rule:#c7d8d5;--sans:system-ui,-apple-system,'Segoe UI',sans-serif}
*{box-sizing:border-box}
body{margin:0;background:#fdfcf9;color:var(--ink);font:clamp(18px,1.32vw,21px)/1.58 Georgia,serif}
main{max-width:47rem;margin:0 auto;padding:clamp(20px,5vw,58px) max(18px,3vw) 72px;overflow-wrap:anywhere}
header{border-top:4px solid var(--teal);padding-top:18px}
header .tag{font:650 .83rem/1.45 var(--sans);text-transform:uppercase;letter-spacing:.1em}
h1{margin:.65rem 0 1.35rem;font-size:clamp(2rem,4.8vw,3.1rem);font-weight:500;line-height:1.09;letter-spacing:-.035em;text-wrap:balance}
h2,h3{font:650 clamp(1.23rem,2vw,1.42rem)/1.28 var(--sans);margin:2.1rem 0 .65rem;letter-spacing:-.018em;text-wrap:balance}
p,ol,ul{margin:.5rem 0 1rem}
li+li{margin-top:.4rem}
a{color:var(--teal);text-decoration-thickness:1px;text-underline-offset:.19em}
a:hover{color:#8a4327}a:focus-visible,summary:focus-visible,button:focus-visible,input:focus-visible{outline:3px solid #cb7436;outline-offset:4px}
article>p:first-child{font-size:1.12em;line-height:1.48}
header nav.routes{padding-top:1rem;border-top:1px solid var(--rule)}
header nav.routes a{display:inline-block}
main nav[aria-label="Validation"]{font:600 .96rem/1.9 var(--sans)}
table.obj{margin:1rem 0}
@media(max-width:540px){main{padding-inline:18px}main table.obj{table-layout:fixed}main table.obj th:first-child{width:30%}}
main p{max-width:68ch}
main .routes,.audit summary,.calc label{font:600 15px/1.55 var(--sans)}
main .routes{display:flex;flex-wrap:wrap;gap:6px 18px;margin:14px 0}
main :is(h2,h3,p,details,section,article){scroll-margin-top:18px}
main :target{outline:2px solid #99c4ba;outline-offset:4px}
.toplinks{display:flex;flex-wrap:wrap;align-items:baseline;gap:6px 18px;font:600 14px/1.55 var(--sans);margin:14px 0 22px}
.toplinks>details,.toplinks>.review-trigger{margin-inline-start:auto}
main .review-trigger{display:block;background:none;border:0;padding:0;color:var(--teal);cursor:pointer;text-align:right;font:inherit;font-weight:700;text-decoration:underline;text-underline-offset:.19em}
@media(max-width:540px){
 .toplinks{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:10px 12px;justify-items:start;font-size:13px}
 .toplinks>a{grid-column:1}
 .toplinks>details,.toplinks>.review-trigger{grid-column:2;grid-row:1;justify-self:end;max-width:11em}
}
.toplinks>details[open]{grid-column:1/-1;grid-row:auto;flex-basis:100%;max-width:none}
dialog.audit{max-width:min(50rem,94vw);max-height:88vh;overflow:auto;padding:clamp(12px,3vw,28px);border:1px solid var(--rule);color:var(--ink)}
dialog.audit::backdrop{background:#10242099}
dialog.audit button{display:block;margin-inline-start:auto;cursor:pointer;background:white;border:1px solid var(--rule);color:var(--teal);padding:6px 12px}
.audit[open] summary{margin-bottom:16px}
main .audit p,main .audit li{font:16px/1.55 var(--sans)}
main table.obj{width:100%;border-collapse:collapse}
main table.obj th,main table.obj td{text-align:left;vertical-align:top;padding:10px 9px 10px 0;border-bottom:1px solid #d3ddda;font:16px/1.48 var(--sans)}
main table.obj th{font-weight:600}
main table.obj thead th{border-block:1px solid #234b48}
main .audit table.obj th:first-child{width:24%}
main .audit td:nth-child(2){white-space:nowrap}
main .audit table{margin-bottom:16px}
main .dm{background:#f1f6f5;color:#153e3d;padding:12px 14px;border-left:3px solid #28796b;margin:14px 0 20px;font-variant-numeric:tabular-nums}
main .dm sub, main .dm sup{line-height:0}
main .review,main header .tag{color:#485963}
main .calc{border:1px solid #b9d2cc;padding:18px;margin:20px 0}
.calc input[type=range]{width:100%;accent-color:#156358}
.calc output{display:block;font-variant-numeric:tabular-nums}
.calc button{background:#fff;font:600 14px var(--sans);padding:9px 12px;border:1px solid #408479;border-radius:4px;color:#16574f;cursor:pointer;margin:8px 0 0}
main figure{margin:18px 0}
main figure svg{width:100%;height:auto;display:block}
main figcaption{font:15px/1.5 var(--sans);color:#405457;margin:8px 0}
@media(max-width:540px){main table.obj th,main table.obj td{font-size:14px}main .audit table.obj{display:block}main .audit table.obj thead{display:none}main .audit table.obj :is(tbody,tr){display:block}main .audit table.obj :is(th,td){display:inline-block;width:auto!important;border:0;padding:4px 4px 0 0}main .audit table.obj td:last-child{display:block;border-bottom:1px solid #ccc;padding-bottom:8px}}
@media print{main .audit,.calc form,main .routes,main .toplinks{display:none}main .dm{break-inside:avoid}}
</style>
"""

LABELS = dict(summary="Summary", specification="Numerical specification", derivation="Derivation")
SECTIONS = {
    "specification": ["Validation", "Premises", "Object", "Inputs", "Equations",
                      "Conditions", "Results", "Example", "Limits"],
    "derivation": ["Premises", "Argument", "Limits", "Lean proof chain"],
    "summary": ["Premises", "Limits", "Use", "Example", "Download and test", "Related proofs"]
}


def shell(pages, role, title, tag, description, body):
    """Use only the current titles, requested sibling pages and authored material."""
    links = " ".join(f'<a href="{escape(pages[k])}">{v}</a>'
                     for k, v in LABELS.items() if k != role and k in pages)
    label = " · ".join(x for x in (tag, LABELS[role]) if x)
    return ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width,initial-scale=1">\n'
            f'<title>{escape(title)}</title>\n<meta name="description" content="{escape(description)}">\n'
            + STYLE + '</head><body>\n'
            f'<main data-page="{role}">\n<header><div class="tag">{escape(label)}</div>'
            f'<h1>{escape(title)}</h1><nav class="routes" aria-label="Other reading paths">{links}</nav>'
            '</header>\n' + body + '\n</main>\n</body></html>\n')


def start(folder, slug, title, section=""):
    if not re.fullmatch(r"[a-z0-9-]+", slug):
        raise ValueError("Use lowercase letters, digits and hyphens")
    pages = {k: slug + ("" if k == "summary" else "-" + k) + ".html" for k in LABELS}
    outputs = {}
    for role, name in pages.items():
        overview = "" if role == "summary" else pages["summary"]
        derivation = "" if role == "derivation" else pages["derivation"]
        text = ('<nav class="toplinks" aria-label="Reading options">\n'
                f'<a href="{derivation}#lean-proof-chain">Lean proof chain</a>\n'
                f'<a href="{overview}#download">Download and test</a>\n'
                f'<a href="{overview}#reading">Related proofs</a>\n'
                '<!-- begin prose report --><!-- end prose report -->\n</nav>\n'
                '<article id="story">\n')
        text += '<p id="promise" data-claim="RESULT">TODO · Ask one question and give the answer.</p>\n'
        if role == "summary":
            text += '<p id="explain" data-claim="RESULT">TODO · Show why the answer follows.</p>\n'
        for i, label in enumerate(SECTIONS[role], 1):
            if role == "summary" and i == 1 or label == "Lean proof chain":
                text += '<p id="return" data-claim="RESULT">TODO · Answer again with the limit.</p>\n</article>\n'
            key = {"Download and test": "download", "Related proofs": "reading"}.get(
                label, label.lower().replace(" ", "-"))
            heading = (str(i) + ". " if role == "specification" else "") + label
            text += f'<h2 id="{key}">{heading}</h2>\n'
            if label == "Validation":
                f = pages["derivation"]
                text += (f'<nav aria-label="Validation"><a href="{f}">Derivation</a><br>\n'
                         f'<a href="{f}#lean-proof-chain">Lean proof chain</a></nav>\n')
            elif key == "download":
                text += '<p>TODO · Link the pinned download, test commands and expected result.</p>\n'
            elif key == "reading":
                text += '<p>TODO · Link the articles, specifications and Lean proofs used here.</p>\n'
            else:
                text += f'<p id="{key}-text" data-claim="RESULT">TODO</p>\n'
        if role == "specification":
            text += ('<p id="return" data-claim="RESULT">TODO · State the computed answer '
                     'and its limit.</p>\n</article>\n')
        full = title if role == "summary" else title + " — " + LABELS[role]
        outputs[name] = shell(pages, role, full, section, "TODO", text)
    plan = dict(slug=slug, author="", repository="", revision="", pages=pages,
                claims={"RESULT": ""}, evidence={"RESULT": {"kind": "theorem", "file": "", "match": ""}},
                required={role: ["RESULT"] for role in LABELS}, reader_links=[],
                readings={role: {"purpose": "", "essential": []} for role in LABELS})
    outputs[slug + "-plan.json"] = json.dumps(plan, indent=2) + "\n"
    if any((folder / f).exists() for f in outputs):
        raise ValueError("A destination already exists. Keep the existing work.")
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in outputs.items():
        with (folder / name).open("x", encoding="utf8", newline="\n") as dst:
            dst.write(content)


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("slug")
    cmd.add_argument("title")
    cmd.add_argument("--section", default="", help="Optional topic label")
    cmd.add_argument("--out", type=Path, required=True, help="Destination for these articles and their plan")
    a = cmd.parse_args()
    try:
        start(a.out, a.slug, a.title, a.section)
    except (ValueError, OSError) as error:
        cmd.error(str(error))
