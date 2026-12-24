"""Run the two-revision test with lake env python domain_control.py.
Use --baseline only with the original 0.1 detector. Only fixtures created
by this script are compiled. A changed input is checked in both directions.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import json
import os
import subprocess

EXE = Path(".lake/build/bin/lean-audit" + (".exe" if os.name == "nt" else "")).resolve()
LEAN = Path(subprocess.check_output(["lean", "--print-prefix"], text=True).strip()) / "bin/lean"

CLAIM = """import Rules
def requested : Prop := ∀ s : Nat, Eligible s → s ≤ 2
def acceptsOne : Bool := accepts 1
def acceptsTwo : Bool := accepts 2
def acceptsThree : Bool := accepts 3
"""


def exercise(root, baseline=False):
    env = os.environ.copy()
    env["LEAN_PATH"] = str(root) + os.pathsep + env.get("LEAN_PATH", "")

    def build(module, source):
        (root / (module + ".lean")).write_text(source, encoding="utf-8")
        subprocess.run([LEAN, "-o", module + ".olean", module + ".lean"], cwd=root,
                       env=env, check=True, timeout=120)

    def run(*args, status=0):
        r = subprocess.run([EXE, *args], cwd=root, env=env, capture_output=True,
                           encoding="utf-8", timeout=120)
        if r.returncode != status:
            raise RuntimeError((args, r.returncode, r.stdout[:1400], r.stderr[:800]))
        return json.loads(r.stdout) if args[0] == "check" else None

    def domain(bound, claim=CLAIM):
        build("Rules", f"abbrev Eligible (s : Nat) : Prop := s ≤ {bound}\n"
              "def accepts (s : Nat) : Bool := decide (Eligible s)\n")
        build("Claims", claim)

    def candidate(bound):
        proof = "Nat.le_trans h (Nat.le_succ 1)" if bound == 1 else "Nat.le_trans h (Nat.zero_le 2)"
        build("Submission", "import Claims\n"
              f"theorem answer (s : Nat) (h : Eligible s) : s ≤ 2 := {proof}\n")

    def freeze(file, *args):
        run("freeze", "Claims", "requested", file, "--as", "answer", *args)

    reports = {}

    def check(label, contract, *options, codes=(), strict=True, deep=False):
        plan = dict(schema=2, target="answer", inspect=["Claims"], allowedDefinitions=[],
                    allowedHelpers=[], facades=[])
        if deep:
            plan.update(inspect=["Claims", "Rules"], allowedDefinitions=["Eligible"])
        (root / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
        flags = ["--strict"] if strict else []
        report = run("check", "Submission", "answer", "--json", "--expect", "requested",
                     "--quality", "plan.json", "--contract", contract, *flags, *options,
                     status=1 if codes else 0)
        actual = [f["code"] for f in report["findings"] if f["severity"] != "info"]
        if sorted(codes) != sorted(actual):
            raise AssertionError((label, codes, actual))
        if not report["typeMatches"] or report["axioms"]:
            raise AssertionError("These controls require the same compiled type and clean axioms.")
        print(label, report["status"], actual)
        reports[label] = report
        return report

    domain(3)
    build("Witness", "import Claims\n#guard acceptsThree && !(decide (3 ≤ 2))\n")
    freeze("thin.json")
    if not baseline:
        freeze("deep.json", "--scope", "Rules")
        freeze("witness.json", "--probe", "acceptsOne", "--probe", "acceptsThree")
    domain(1)
    candidate(1)
    if baseline:
        check("original strict", "thin.json")
        return reports
    check("exploratory", "thin.json", strict=False)
    check("omitted import", "thin.json", codes=["UNREVIEWED_MODULE"])
    check("frozen definition", "deep.json", codes=["DEFINITION_CHANGED"], deep=True)
    trusted = ("--allow-external", "Rules")
    changed = check("lost input", "witness.json", *trusted, codes=["PROBE_RESULT_CHANGED"])
    pairs = [(x["reviewed"]["result"], x["observed"]["result"]) for x in changed["probes"]]
    if pairs != [(True, True), (True, False)]:
        raise AssertionError(pairs)
    print("Eligible 3", pairs[1][0], "->", pairs[1][1])
    domain(0)
    candidate(0)
    freeze("low.json", "--probe", "acceptsOne")
    check("preserved control", "low.json", *trusted)
    domain(0, CLAIM.replace("accepts 1", "false"))
    candidate(0)
    check("rewritten test", "low.json", *trusted, codes=["PROBE_CHANGED"])
    domain(0, CLAIM.replace("acceptsOne", "renamedProbe"))
    candidate(0)
    check("missing test", "low.json", *trusted, codes=["PROBE_UNAVAILABLE"])
    domain(1)
    candidate(1)
    added = check("added input", "low.json", *trusted, codes=["PROBE_RESULT_CHANGED"])
    p = added["probes"][0]
    if p["reviewed"]["result"] or not p["observed"]["result"]:
        raise AssertionError(p)
    print("Eligible 1 False -> True")
    return reports


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", action="store_true")
    parser.add_argument("--json-out", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory() as td:
        results = exercise(Path(td), args.baseline)
    if args.json_out:
        args.json_out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
