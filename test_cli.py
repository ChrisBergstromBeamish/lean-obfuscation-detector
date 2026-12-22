"""Black-box regression tests. Run from the repository with lake env python test_cli.py."""
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

EXE = Path(".lake/build/bin/lean-audit" + (".exe" if os.name == "nt" else "")).resolve()


def invoke(*args, code=0, env=None):
    result = subprocess.run([EXE, *args], text=True, capture_output=True,
                            encoding="utf-8", env=env, timeout=90)
    if result.returncode != code:
        raise AssertionError((args, result.returncode, result.stderr, result.stdout[:800]))
    return result.stdout


def check(name, *args, code=0):
    return json.loads(invoke("check", "AuditCases", "AuditCases." + name,
                             "--json", *args, code=code))


def signals(report):
    return [f["code"] for f in report["findings"] if f["severity"] != "info"]


class DetectorTests(unittest.TestCase):
    def test_used_and_unused(self):
        for name, expected in [
            ("direct", "ASSUMPTION_MATCHES_GOAL"),
            ("viaDefinition", "DEFINITION_EMBEDS_GOAL"),
            ("viaField", "FIELD_EMBEDS_GOAL"),
            ("viaInstance", "INSTANCE_EMBEDS_GOAL"),
            ("inactive", "UNUSED_HYPOTHESIS"),
        ]:
            with self.subTest(name=name):
                report = check(name)
                self.assertEqual(signals(report), [expected])
                self.assertEqual(report["status"], "REVIEW")
                finding = report["findings"][0]
                self.assertEqual(finding["path"][0], report["target"])
                self.assertGreater(finding["line"], 0)
                if name == "viaDefinition":
                    self.assertEqual(finding["path"][1:],
                                     ["AuditCases.Calibrated", "AuditCases.InBand"])
                if name == "inactive":
                    self.assertFalse(report["binders"][-1]["used"])
        self.assertEqual(check("direct", "--strict", code=1)["status"], "BLOCK")

    def test_same_type_different_trust(self):
        ok = check("derived", "--expect", "AuditCases.requested")
        self.assertIs(ok["typeMatches"], True)
        self.assertEqual(ok["axioms"], [])
        self.assertEqual(signals(ok), [])
        self.assertIn("AuditCases.retainBoost", ok["bodyReachable"])
        self.assertNotIn("AuditCases.liftSignal", ok["typeReachable"])
        self.assertIn("AuditCases.viaAxiom", ok["inactive"])
        bad = check("viaAxiom", "--expect", "AuditCases.requested", code=1)
        self.assertEqual(ok["statement"], bad["statement"])
        self.assertIs(bad["typeMatches"], True)
        self.assertEqual(signals(bad), ["CUSTOM_AXIOM"])
        self.assertEqual(bad["findings"][0]["path"],
                         ["AuditCases.viaAxiom", "AuditCases.factoryReport", "AuditCases.factoryClaim"])

    def test_focus_and_optional_input(self):
        r = check("missingReading", "--focus", "AuditCases.selected",
                  "--focus", "AuditCases.factoryClaim")
        self.assertEqual(signals(r), ["OPTION_IN_DEFINITION"])
        self.assertIn("none", r["focus"][0]["detail"])
        self.assertEqual(r["focus"][0]["path"], ["AuditCases.missingReading", "AuditCases.selected"])
        self.assertEqual(r["focus"][1]["role"], "inactive")
        self.assertEqual(r["focus"][1]["path"], [])

    def test_domain(self):
        bare = check("narrowed")
        self.assertEqual(bare["contract"], "unchecked")
        self.assertIsNone(bare["typeMatches"])
        bad = check("narrowed", "--expect", "AuditCases.unrestricted", code=1)
        self.assertEqual(signals(bad), ["TYPE_MISMATCH"])
        self.assertIs(bad["typeMatches"], False)
        self.assertEqual(signals(check("counterexample")), [])

    def test_contract_and_policy(self):
        with TemporaryDirectory() as td:
            p = Path(td) / "baseline.json"
            args = ["freeze", "AuditCases", "AuditCases.requested", p, "--as", "AuditCases.derived"]
            invoke(*args)
            invoke(*args, code=2)  # refuse overwriting an approved file
            c = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(check("derived", "--contract", p)["contract"], "matched")
            self.assertIn("TARGET_CHANGED", signals(check("viaAxiom", "--contract", p, code=1)))
            self.assertIn("STATEMENT_CHANGED", signals(check("inactive", "--contract", p, code=1)))
            c.update(required=["AuditCases.counterexample"], forbidden=["AuditCases.liftSignal"])
            p.write_text(json.dumps(c), encoding="utf-8")
            r = check("derived", "--contract", p, code=1)
            self.assertEqual(signals(r), ["MISSING_REQUIRED", "FORBIDDEN_DEPENDENCY"])
            c["forbiden"] = []
            p.write_text(json.dumps(c), encoding="utf-8")
            invoke("check", "AuditCases", "AuditCases.derived", "--contract", p, code=2)

    def test_changed_definition_and_imported_hole(self):
        lean = Path(subprocess.check_output(["lean", "--print-prefix"], text=True).strip()) / "bin/lean"
        with TemporaryDirectory() as td:
            env = os.environ.copy()
            env["LEAN_PATH"] = td + os.pathsep + env.get("LEAN_PATH", "")

            def build(module, source):
                Path(td, module + ".lean").write_text(source, encoding="utf-8")
                subprocess.run([lean, "-o", module + ".olean", module + ".lean"], cwd=td,
                               capture_output=True, env=env, check=True, timeout=90)

            def build_candidate(value):
                build("Domain", f"def reading : Nat := {value}\n")
                build("Candidate", "import Domain\ntheorem reflexive : reading = reading := rfl\n")

            build_candidate(1)
            p = Path(td) / "locked.json"
            invoke("freeze", "Candidate", "reflexive", p, "--scope", "Domain", env=env)
            args = ["check", "Candidate", "reflexive", "--contract", p, "--json"]
            self.assertIn("DEFINITION_MISSING", signals(json.loads(invoke(*args, env=env, code=1))))
            build_candidate(2)
            changed = json.loads(invoke(*args, "--scope", "Domain", env=env, code=1))
            self.assertIn("DEFINITION_CHANGED", signals(changed))
            self.assertNotIn("STATEMENT_CHANGED", signals(changed))

            build("Trust", "theorem hole : False := by sorry\n")
            build("UseTrust", "import Trust\ntheorem downstream : False := hole\n")
            bad = json.loads(invoke("check", "UseTrust", "downstream", "--json", env=env, code=1))
            self.assertIn("SORRY", signals(bad))

    def test_invalid_inputs_and_export(self):
        for args in [["AuditCases.Detector"], ["nowhere"], ["AuditCases.derived", "--unknown"],
                     ["AuditCases.derived", "--scope", "MissingModule"],
                     ["AuditCases.derived", "--expect", "AuditCases.derived"]]:
            invoke("check", "AuditCases", *args, code=2)
        graph = json.loads(invoke("export", "AuditCases"))
        self.assertEqual(graph["schema"], 1)
        self.assertIn("AuditCases.derived", {d["name"] for d in graph["declarations"]})


if __name__ == "__main__":
    unittest.main(verbosity=2)
