"""Read-only inventory of two source checkouts. No Lean execution or network access."""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

HERE = Path(__file__).resolve().parent


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.names = set()

    def handle_starttag(self, tag, attrs):
        href = dict(attrs).get("href")
        if tag == "a" and href:
            self.names.add(Path(unquote(urlsplit(href).path)).name)


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def scan(site, theory):
    plan = json.loads((HERE / "chain-map.json").read_text(encoding="utf8"))
    config, db = plan["site"], plan["database"]
    root = site / config["modules"]
    modules = {p.stem:p for p in sorted(root.glob("*.lean"))}
    if not modules:
        raise ValueError("No current Lean modules at " + str(root))
    sources = {}
    findings = []
    for module, file in modules.items():
        text = file.read_text(encoding="utf-8-sig")
        imports = re.findall(r"(?m)^\s*(?:public\s+)?import\s+([\w.]+)", text)
        sources[module] = dict(source=file.relative_to(site).as_posix(), sha256=digest(file),
                               localImports=sorted(set(imports) & set(modules)))
    for chain in config["chains"]:
        module = chain["module"]
        page = site / chain["page"]
        if module not in modules or not page.is_file():
            findings.append(dict(code="MISSING_CHAIN_OR_PAGE", module=module))
            continue
        links = Links()
        links.feed(page.read_text(encoding="utf-8-sig"))
        if modules[module].name not in links.names:
            findings.append(dict(code="NO_DIRECT_LEAN_LINK", page=chain["page"], module=module))
        sources[module]["entry"] = chain["entry"]
        sources[module]["policy"] = chain["policy"]
    premises = {}
    for name in [*db["rootObjects"].values(), *db["otherPremises"]]:
        matches = list((theory/db["source"]/name/"lean").glob("*.lean"))
        if len(matches) != 1:
            findings.append(dict(code="CHECK_PREMISE_OWNER", name=name, files=len(matches)))
            continue
        file = matches[0]
        premises[name] = dict(source=file.relative_to(theory).as_posix(), sha256=digest(file))
        if file.stem in modules:
            equal = sources[file.stem]["sha256"] == premises[name]["sha256"]
            premises[name]["siteCopy"] = "identical" if equal else "different"
            if not equal:
                findings.append(dict(code="PREMISE_DRIFT", name=name))
    groups = {}
    earlier = {}
    for path in config["earlier"]:
        files = sorted((site/path).glob("*.lean"))
        earlier[path] = len(files)
        if not files:
            findings.append(dict(code="MISSING_EARLIER_SOURCE", source=path))
        for file in files:
            groups.setdefault(digest(file), []).append(file.relative_to(site).as_posix())
    copies = [paths for paths in groups.values() if len(paths)>1]
    context = {rel:(theory/rel).is_file() for rel in plan["theory"]["contextOnly"]}
    return dict(schema=1, modules=sources, premises=premises, earlier=earlier,
                identicalEarlierSources=copies, contextOnlyPresence=context, findings=findings)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("theory", type=Path)
    args = parser.parse_args()
    print(json.dumps(scan(args.site, args.theory), indent=2))
