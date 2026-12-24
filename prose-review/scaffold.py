"""Start a page set in the same directory as the site's numerical template."""
import argparse
from html import escape
import json
from pathlib import Path
import re

STYLE = """
<style>
main{overflow-wrap:anywhere}
main p{max-width:68ch}
main .routes,.audit summary,.calc label{font:600 15px/1.55 var(--sans)}
main .routes{display:flex;flex-wrap:wrap;gap:6px 18px;margin:14px 0}
main :is(h2,h3,p,details,section,article){scroll-margin-top:18px}
main :target{outline:2px solid #99c4ba;outline-offset:4px}
main .audit{margin:20px 0;border-block:1px solid #cbd7d5;padding:10px 0}
.audit summary{color:#125e55;cursor:pointer}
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
main .review,.side .n,main header .tag{color:#485963}
main .calc{border:1px solid #b9d2cc;padding:18px;margin:20px 0}
.calc input[type=range]{width:100%;accent-color:#156358}
.calc output{display:block;font-variant-numeric:tabular-nums}
.calc button{background:#fff;font:600 14px var(--sans);padding:9px 12px;border:1px solid #408479;border-radius:4px;color:#16574f;cursor:pointer;margin:8px 0 0}
main figure{margin:18px 0}
main figure svg{width:100%;height:auto;display:block}
main figcaption{font:15px/1.5 var(--sans);color:#405457;margin:8px 0}
@media(max-width:540px){main table.obj th,main table.obj td{font-size:14px}main .audit table.obj{display:block}main .audit table.obj thead{display:none}main .audit table.obj :is(tbody,tr){display:block}main .audit table.obj :is(th,td){display:inline-block;width:auto!important;border:0;padding:4px 4px 0 0}main .audit table.obj td:last-child{display:block;border-bottom:1px solid #ccc;padding-bottom:8px}}
@media print{main .audit,.calc form,main .routes{display:none}main .dm{break-inside:avoid}}
</style>
"""

LABELS = dict(summary="Summary", specification="Numerical specification", derivation="Derivation")
SECTIONS = {
    "specification": ["Validation", "Premises", "Object", "Inputs", "Equations",
                      "Conditions", "Results", "Example", "Limits"],
    "derivation": ["Premises", "Argument", "Limits", "Lean proof chain"],
    "summary": ["Premises", "Limits", "Use", "Example"]
}


def shell(template, navigation, pages, role, title, tag, description, body):
    """Keep site typography from the specification, and section navigation from the chosen topic."""
    if ("<body" not in template or "<main" not in navigation or "<body" not in navigation
            or "</main>" not in template):
        raise ValueError("Expected a site template and a section page with main")
    head = template.split("<body", 1)[0]
    head = re.sub(r"<title>.*?</title>", lambda _: "<title>" + escape(title) + "</title>", head, flags=re.S)
    head = re.sub(r'<meta name="description".*?>',
                  lambda _: '<meta name="description" content="' + escape(description) + '">', head)
    top = "<body" + navigation.split("<body", 1)[1].split("<main", 1)[0]
    if 'aria-current="page"' in top:
        raise ValueError("Restore the old current page as a normal link in the navigation source")
    links = " ".join(f'<a href="{pages[k]}">{v}</a>' for k, v in LABELS.items() if k != role)
    return (head.replace("</head>", STYLE + "</head>") + top +
            f'<main data-page="{role}">\n<header><div class="tag">{escape(tag)}</div>'
            f'<h1>{escape(title)}</h1><nav class="routes" aria-label="Other reading paths">{links}</nav>'
            '</header>\n' + body + '\n</main>' + template.split("</main>", 1)[1])


def start(folder, slug, title, section, template, nav, nav_url):
    if not re.fullmatch(r"[a-z0-9-]+", slug):
        raise ValueError("Use lowercase letters, digits and hyphens")
    pages = {k: slug + ("" if k == "summary" else "-" + k) + ".html" for k in LABELS}
    src = template.read_text(encoding="utf-8-sig")
    n = nav.read_text(encoding="utf-8-sig")
    n = re.sub(r'<li aria-current="page">(<span class="n">.*?</span>)<span class="t">(.*?)</span></li>',
               lambda m: '<li>' + m[1] + '<a href="' + escape(nav_url) + '">' + m[2] + '</a></li>', n)
    outputs = {}
    for role, name in pages.items():
        text = '<!-- begin prose report --><!-- end prose report -->\n<article id="story">\n'
        text += '<p id="promise" data-claim="RESULT">TODO · Ask one question and give the answer.</p>\n'
        if role == "summary":
            text += '<p id="explain" data-claim="RESULT">TODO · Show why the answer follows.</p>\n'
        for i, label in enumerate(SECTIONS[role], 1):
            if role == "summary" and i == 1 or label == "Lean proof chain":
                text += '<p id="return" data-claim="RESULT">TODO · Answer again with the limit.</p>\n</article>\n'
            key = label.lower().replace(" ", "-")
            heading = (str(i) + ". " if role == "specification" else "") + label
            text += f'<h2 id="{key}">{heading}</h2>\n'
            if label == "Validation":
                f = pages["derivation"]
                text += (f'<nav aria-label="Validation"><a href="{f}">Derivation</a><br>\n'
                         f'<a href="{f}#lean-proof-chain">Lean proof chain</a></nav>\n')
            else:
                text += f'<p id="{key}-text" data-claim="RESULT">TODO</p>\n'
        if role == "specification":
            text += ('<p id="return" data-claim="RESULT">TODO · State the computed answer '
                     'and its limit.</p>\n</article>\n')
        full = title if role == "summary" else title + " — " + LABELS[role]
        outputs[name] = shell(src, n, pages, role, full, section, "TODO", text)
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
    cmd.add_argument("--section", required=True)
    cmd.add_argument("--template", type=Path, required=True)
    cmd.add_argument("--nav", type=Path, required=True)
    a = cmd.parse_args()
    if a.nav.resolve().parent != a.template.resolve().parent:
        cmd.error("Keep both templates in the destination directory for relative links")
    try:
        start(a.template.parent, a.slug, a.title, a.section, a.template, a.nav, a.nav.name)
    except (ValueError, OSError) as error:
        cmd.error(str(error))
