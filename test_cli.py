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
    def quality(self, target, *args, helpers=(), facades=(), code=0, **more):
        with TemporaryDirectory() as td:
            p = Path(td) / "quality.json"
            plan = dict(schema=more.pop("schema",1), target="AuditCases."+target, inspect=[],
                        allowedHelpers=["AuditCases."+k for k in helpers],
                        facades=["AuditCases."+k for k in facades], **more)
            p.write_text(json.dumps(plan), encoding="utf-8")
            return check(target, "--quality", p, *args, code=code) if code != 2 else invoke(
                "check", "AuditCases", "AuditCases."+target, "--quality", p, *args, code=2)

    def test_certificate_does_not_restrict_inputs(self):
        expected = ("--expect", "AuditCases.requested")
        r = check("carried", *expected, "--strict", code=1)
        self.assertTrue(r["typeMatches"])
        self.assertEqual(r["axioms"], [])
        flags = [f for f in r["findings"] if f["severity"] != "info"]
        self.assertEqual({f["code"] for f in flags}, {"PREDICATE_ALWAYS_TRUE"})
        self.assertEqual({f["declaration"] for f in flags},
                         {"AuditCases.allInputs", "AuditCases.gateAlias"})
        for f in flags:
            self.assertEqual(f["path"][0], r["target"])
            self.assertEqual(f["path"][-1], f["declaration"])
            self.assertNotIn(f["declaration"], r["typeReachable"])
        self.assertIn("AuditCases.notUsed", r["inactive"])
        self.assertEqual(check("carried", *expected)["status"], "REVIEW")
        self.assertEqual(check("derived", *expected, "--strict")["status"], "NO_FLAGS")

    def test_empty_and_reflexive(self):
        r = check("emptyGuard")
        self.assertIn("PREDICATE_ALWAYS_FALSE", signals(r))
        self.assertIn("EMPTY_DOMAIN", signals(r))
        self.assertIn("EMPTY_DOMAIN", signals(check("noMembers")))
        self.assertIn("REFLEXIVE_PREDICATE", signals(check("assigned")))
        self.assertEqual(signals(check("appliedTwice")), ["TRIVIAL_CONCLUSION"])
        self.assertEqual(signals(check("legit")), [])

    def test_strict_claim_required(self):
        self.assertEqual(signals(check("derived", "--strict", code=1)), ["CLAIM_UNCHECKED"])
        plan = ("--quality", "chain-review/example.json")
        self.assertEqual(signals(check("derived", *plan, "--strict", code=1)), ["CLAIM_UNCHECKED"])
        with TemporaryDirectory() as td:
            p = Path(td) / "ok.json"
            invoke("freeze", "AuditCases", "AuditCases.requested", p, "--as", "AuditCases.derived")
            r = check("derived", "--contract", p, "--strict")
            self.assertEqual(r["status"], "NO_FLAGS")

    def test_boundary_uses_module_not_namespace(self):
        lean = Path(subprocess.check_output(["lean", "--print-prefix"], text=True).strip()) / "bin/lean"
        with TemporaryDirectory() as td:
            env = os.environ.copy()
            env["LEAN_PATH"] = td + os.pathsep + env.get("LEAN_PATH", "")
            for module, source in [
                ("InitOther", "theorem Init.borrowed (n : Nat) : n ≤ n+1 := Nat.le_succ n\n"),
                ("Top", "import InitOther\ndef wanted : Prop := ∀ n : Nat, n ≤ n+1\n"
                        "theorem answer (n : Nat) : n ≤ n+1 := Init.borrowed n\n")]:
                Path(td, module + ".lean").write_text(source, encoding="utf-8")
                subprocess.run([lean, "-o", module + ".olean", module + ".lean"], cwd=td,
                               capture_output=True, env=env, check=True, timeout=90)
            args = ["check", "Top", "answer", "--json", "--strict", "--expect", "wanted"]
            r = json.loads(invoke(*args, env=env, code=1))
            self.assertEqual(r["externalModules"]["Init.borrowed"], "InitOther")
            self.assertEqual(signals(r), ["UNREVIEWED_MODULE"])
            self.assertEqual(r["findings"][0]["path"], ["answer", "Init.borrowed"])
            inside = json.loads(invoke(*args, "--scope", "InitOther", env=env))
            approved = json.loads(invoke(*args, "--allow-external", "InitOther", env=env))
            self.assertEqual(approved["allowedExternal"], ["Init", "InitOther"])
            self.assertIn("Init.borrowed", approved["external"])
            self.assertIn("Init.borrowed", inside["active"])
            self.assertEqual(inside["status"], "NO_FLAGS")

    def test_conflicting_guards_and_truth(self):
        for name in ("conflicting", "conflictReverse"):
            self.assertIn("CONTRADICTORY_GUARDS", signals(check(name)))
        self.assertEqual(signals(check("automatic")), ["TRIVIAL_CONCLUSION"])
        self.assertNotIn("CONTRADICTORY_GUARDS", signals(check("legit")))

    def test_contract_versions_and_probes(self):
        self.assertEqual(invoke("--version").strip(), "lean-audit 0.4.0")
        with TemporaryDirectory() as td:
            p = Path(td) / "old.json"
            args = ["freeze", "AuditCases", "AuditCases.requested", p, "--as", "AuditCases.derived"]
            invoke(*args)
            old = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(old["schema"], 3)
            self.assertEqual(old["probes"], [])
            for lock in old["definitions"]:
                self.assertRegex(lock["typeHash"], "^sha256:[0-9a-f]{64}$")
            self.assertEqual(check("derived", "--contract", p, "--strict")["status"], "NO_FLAGS")
            # The same contract as 0.3.0 wrote it, with 32-bit hashes.
            rows = {d["name"]: d for d in json.loads(invoke("export", "AuditCases"))["declarations"]}
            weak = {k: v for k, v in old.items() if k != "probes"}
            weak["schema"] = 1
            weak["statementHash"] = rows["AuditCases.requested"]["valueHash"]
            weak["definitions"] = [dict(d, typeHash=rows[d["name"]]["typeHash"], valueHash=
                                        d["valueHash"] and rows[d["name"]]["valueHash"])
                                   for d in old["definitions"]]
            p.write_text(json.dumps(weak), encoding="utf-8")
            r = check("derived", "--contract", p)
            self.assertEqual((r["status"], r["contract"], signals(r)),
                             ("REVIEW", "matched", ["WEAK_FINGERPRINT"]))
            self.assertEqual(check("derived", "--contract", p, "--strict", code=1)["status"], "BLOCK")
            p.write_text(json.dumps(dict(weak, schema=3, probes=[])), encoding="utf-8")
            invoke("check", "AuditCases", "AuditCases.derived", "--contract", p, code=2)
            p.unlink()
            for name in ("AuditCases.boosted", "AuditCases.requested", "missing"):
                invoke(*args, "--probe", name, code=2)
                self.assertFalse(p.exists())
            opt = ["--probe", "AuditCases.cleanProbe"]
            invoke(*args, *opt, *opt, code=2)
            self.assertIn("AuditCases.cleanProbe is true", invoke(*args, *opt))
            spec = json.loads(p.read_text(encoding="utf-8"))
            self.assertEqual(spec["schema"], 3)
            r = check("derived", "--contract", p, "--strict")
            self.assertTrue(r["probes"][0]["observed"]["result"])
            self.assertNotIn("AuditCases.cleanProbe", r["active"])
            for broken in (dict(spec, schema=1), dict(spec, schema=2, probes=[]), dict(spec, schema=4),
                           dict(spec, probes=spec["probes"]*2)):
                p.write_text(json.dumps(broken), encoding="utf-8")
                invoke("check", "AuditCases", "AuditCases.derived", "--contract", p, code=2)

    def test_claim_only_dependency(self):
        lean = Path(subprocess.check_output(["lean", "--print-prefix"], text=True).strip()) / "bin/lean"
        with TemporaryDirectory() as td:
            env = os.environ.copy()
            env["LEAN_PATH"] = td + os.pathsep + env.get("LEAN_PATH", "")
            for module, source in [
                ("Rules", "abbrev Eligible (s : Nat) : Prop := s ≤ 1\n"),
                ("Claims", "import Rules\ndef wanted : Prop := ∀ n : Nat, Eligible n → n ≤ 2\n"),
                ("Submission", "import Claims\ntheorem answer (n : Nat) (h : n ≤ 1) : n ≤ 2 :=\n"
                               "  Nat.le_trans h (Nat.le_succ 1)\n")]:
                Path(td, module + ".lean").write_text(source, encoding="utf-8")
                subprocess.run([lean, "-o", module + ".olean", module + ".lean"], cwd=td,
                               capture_output=True, env=env, check=True, timeout=90)
            args = ["check", "Submission", "answer", "--json", "--strict", "--expect", "wanted", "--scope", "Claims"]
            r = json.loads(invoke(*args, env=env, code=1))
            self.assertTrue(r["typeMatches"])
            self.assertNotIn("Eligible", r["external"])
            self.assertEqual(signals(r), ["UNREVIEWED_MODULE"])
            self.assertIn(["wanted", "Eligible"], [f["path"] for f in r["findings"]])
            self.assertEqual(json.loads(invoke(*args, "--scope", "Rules", env=env))["status"], "NO_FLAGS")

    def test_design_inventory(self):
        def audit(names):
            return self.quality("derived","--expect","AuditCases.requested",schema=2,
                                helpers=["liftSignal","retainBoost"],allowedDefinitions=names)
        missing=audit([])
        self.assertIn("UNPLANNED_DEFINITION",signals(missing))
        self.assertIn("AuditCases.boosted",missing["quality"]["unplannedDefinitions"])
        self.assertEqual(audit(["AuditCases.boosted"])["status"],"NO_FLAGS")
        stale=audit(["AuditCases.boosted","AuditCases.selected"])
        self.assertIn("UNUSED_PLAN_ENTRY",signals(stale))
        self.assertIn("AuditCases.selected",stale["quality"]["unusedPlan"])
        changed=self.quality("narrowed","--expect","AuditCases.unrestricted",schema=2,
                             allowedDefinitions=["AuditCases.clipped"],code=1)
        self.assertTrue(changed["quality"]["premises"])
        self.assertIn("NEW_PREMISE_CANDIDATE",signals(changed))
        self.assertIn("OPEN_OBLIGATION",signals(changed))
        self.quality("derived",schema=2,code=2)

    def test_gap_without_added_premise(self):
        single=self.quality("single","--expect","AuditCases.requested",schema=2,code=1,
                            helpers=["derived","liftSignal","retainBoost"],
                            allowedDefinitions=["AuditCases.boosted"])
        self.assertIn("OPEN_OBLIGATION",signals(single))
        self.assertNotIn("NEW_PREMISE_CANDIDATE",signals(single))

    def test_quality_specialization(self):
        for candidate, claim in [("narrowed","unrestricted"), ("single","requested")]:
            r = self.quality(candidate, "--expect", "AuditCases."+claim, code=1)
            self.assertIn("TYPE_MISMATCH", signals(r))
            self.assertIn("POSSIBLE_SPECIALIZATION", signals(r))
            self.assertEqual(r["quality"]["generality"], "CHANGED")
        self.assertIn("CLAIM_UNCHECKED", signals(self.quality("narrowed")))

    def test_quality_scope(self):
        broader = self.quality("derived", "--expect", "AuditCases.boundedRequest",
                               helpers=["liftSignal","retainBoost"], code=1)
        self.assertIn("POSSIBLE_EXPANSION", signals(broader))
        self.assertEqual(broader["quality"]["scope"], "REVIEW")
        r = self.quality("derived", "--expect", "AuditCases.requested", helpers=["liftSignal"])
        self.assertEqual(r["quality"]["unplanned"], ["AuditCases.retainBoost"])
        self.assertEqual(r["status"], "REVIEW")
        self.assertEqual(r["findings"][0]["path"], ["AuditCases.derived","AuditCases.retainBoost"])
        self.quality("derived", "--strict", "--expect", "AuditCases.requested", code=1)
        self.quality("derived", extraField="misspelled", code=2)
        r = check("derived", "--quality", "chain-review/example.json", "--expect", "AuditCases.requested")
        self.assertEqual(r["status"], "NO_FLAGS")
        self.assertEqual(r["quality"]["generality"], "MATCHED")
        invoke("check","AuditCases","AuditCases.single","--quality","chain-review/example.json",code=2)

    def test_quality_forwarding(self):
        helpers=["liftSignal","retainBoost","derived"]
        r = self.quality("forwarded", "--expect", "AuditCases.requested", helpers=helpers)
        self.assertIn("SAME_STATEMENT_FORWARDING", signals(r))
        self.assertEqual(r["quality"]["elegance"], "REVIEW")
        self.assertEqual(r["quality"]["repeatedStatements"],
                         [["AuditCases.derived", "AuditCases.forwarded"]])
        r = self.quality("forwarded", "--expect", "AuditCases.requested", helpers=helpers, facades=["forwarded"])
        self.assertEqual(r["status"], "NO_FLAGS")
        self.assertEqual(self.quality("inactive")["quality"]["elegance"], "REVIEW")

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
        declarations = {d["name"]: d for d in graph["declarations"]}
        self.assertIn("AuditCases.factoryClaim", declarations["AuditCases.viaAxiom"]["axioms"])
        self.assertEqual(declarations["AuditCases.derived"]["axioms"], [])
        self.assertIn("AuditCases.derived", {d["name"] for d in graph["declarations"]})


if __name__ == "__main__":
    unittest.main(verbosity=2)
