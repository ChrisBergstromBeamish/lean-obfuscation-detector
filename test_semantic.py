"""Black-box T24 regression tests. Run lake env python test_semantic.py -v."""
import copy
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

BASE = Path(__file__).resolve().parent
EXE = BASE / ".lake/build/bin" / ("lean-audit.exe" if os.name == "nt" else "lean-audit")
SCOPE = ("--scope", "SemanticClaims", "--scope", "SemanticAudit")
Q = "SemanticClaims.question"
B = "SemanticClaims.obligation"
A = "SemanticCases.answer"
C = "SemanticCases.certificate"


class SemanticTests(unittest.TestCase):
    @classmethod
    def call(cls, *args, code=0):
        result = subprocess.run([EXE, *args], cwd=cls.root, env=cls.env, text=True,
                                capture_output=True, encoding="utf-8", timeout=120)
        if result.returncode != code:
            raise AssertionError((args, result.returncode, result.stderr[:600], result.stdout[:900]))
        return result.stdout

    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.env = os.environ.copy()
        cls.env["LEAN_PATH"] = os.pathsep.join([
            str(cls.root), str(BASE / ".lake/build/lib/lean"), cls.env.get("LEAN_PATH", "")])
        for source, target, name in [(Q, A, "q.json"), (B, C, "b.json")]:
            cls.call("freeze", "SemanticClaims", source, name, "--as", target,
                     "--scope", "SemanticAudit")
        cls.q, cls.b = [json.loads((cls.root / f).read_text(encoding="utf-8"))
                        for f in ["q.json", "b.json"]]
        # Intentional invalid trust examples are confined to a temporary project.
        def build(module, src):
            (cls.root / (module + ".lean")).write_text(src, encoding="utf-8")
            proc = subprocess.run(["lean", "-o", module+".olean", module+".lean"], cwd=cls.root,
                                  env=cls.env, text=True, encoding="utf-8", capture_output=True,
                                  timeout=120)
            if proc.returncode:
                raise AssertionError((module, proc.stdout, proc.stderr))
        build("Foreign", """import SemanticClaims
open SemanticAudit SemanticClaims
axiom borrowed : Certified compact expanded objective
theorem hidden : Certified compact expanded objective := borrowed
""")
        build("Controls", """import SemanticCases
import Foreign
open SemanticAudit SemanticClaims
namespace Controls
theorem assumed : Certified compact expanded objective := hidden
theorem assumedAnswer : objective compact := recover assumed
theorem admitted : Certified compact expanded objective := by sorry
theorem admittedAnswer : objective compact := recover admitted
theorem duplicate : Certified compact expanded objective := SemanticCases.certificate
theorem duplicateAnswer : objective compact := recover duplicate
def identityClaim : Prop := Certified compact compact objective
def irrelevant (_ : Model Nat Nat) : Prop := 1 < (2 : Nat)
def irrelevantRequest : Prop := Certified compact expanded irrelevant
def irrelevantQuestion : Prop := irrelevant compact
theorem irrelevantProof : Certified compact expanded irrelevant :=
  ⟨⟨1, Nat.zero_lt_succ 0⟩, SemanticCases.certificate.same, Nat.lt_succ_self 1⟩
theorem irrelevantAnswer : irrelevant compact := recover irrelevantProof
end Controls
""")

    def run_pair(self, *, answer=A, cert=C, module="SemanticCases", q=None, b=None,
                 scope=SCOPE, code=1, extra=()):
        # Changes here construct adversarial inputs. Real contracts stay frozen.
        q = dict(self.q if q is None else q, target=answer)
        b = dict(self.b if b is None else b, target=cert)
        for name, spec in [("quest.json",q),("bridge.json",b)]:
            (self.root/name).write_text(json.dumps(spec),encoding="utf-8")
        s = self.call("semantic", module, answer, "quest.json", "bridge.json",
                      *scope, "--json", *extra, code=code)
        if code==2:
            return None
        r=json.loads(s)
        self.assertEqual(r["status"], "NO_FLAGS" if code==0 else "BLOCK")
        self.assertTrue(r["strict"] and r["certificate"]["strict"] and r["answer"]["strict"])
        return r

    def test_valid_expansion(self):
        r=self.run_pair(code=0)
        self.assertEqual(r["binding"]["code"],"BOUND")
        self.assertTrue(r["questionSourceMatched"] and r["bridgeSourceMatched"])
        for k in ["answer","certificate"]:
            self.assertTrue(r[k]["typeMatches"])
            self.assertEqual(r[k]["contract"],"matched")
            self.assertEqual(r[k]["summary"]["warnings"],0)
        self.assertIn("SemanticCases.expandedAnswer",r["certificate"]["active"])

    def test_mathematically_valid_answer_bypasses_certificate(self):
        r=self.run_pair(answer="SemanticCases.independent")
        self.assertEqual(r["binding"]["code"],"SEMANTIC_RETURN")
        self.assertTrue(r["answer"]["typeMatches"])

    def test_different_proof_of_same_proposition(self):
        r=self.run_pair(module="Controls",answer="Controls.duplicateAnswer",
                        scope=SCOPE+("--scope","SemanticCases"))
        self.assertEqual(r["binding"]["code"],"SEMANTIC_LINK")
        self.assertTrue(r["certificate"]["typeMatches"])

    def test_one_way_and_extra_guard(self):
        for name in ("oneWay","guarded"):
            with self.subTest(name=name):
                r=self.run_pair(cert="SemanticCases."+name)
                self.assertFalse(r["certificate"]["typeMatches"])
                self.assertEqual(r["binding"]["code"],"SEMANTIC_CERTIFICATE")

    def test_changed_expansion_lock(self):
        b=copy.deepcopy(self.b)
        next(d for d in b["definitions"] if d["name"]=="SemanticClaims.expanded")["valueHash"]="stale"
        r=self.run_pair(b=b)
        self.assertFalse(r["bridgeSourceMatched"])
        self.assertEqual(r["certificate"]["contract"],"failed")
        self.assertIn("DEFINITION_CHANGED",[f["code"] for f in r["certificate"]["findings"]])

    def test_bad_original_lock(self):
        r=self.run_pair(q=dict(self.q, statementHash="old"))
        self.assertFalse(r["questionSourceMatched"])
        self.assertEqual(r["answer"]["contract"],"failed")

    def test_no_scope_shortcut(self):
        r=self.run_pair(scope=("--scope","SemanticClaims","--allow-external","SemanticAudit"))
        self.assertIn("SemanticAudit.recover",r["missingScope"])

    def test_wrong_contract_shape(self):
        r=self.run_pair(b=dict(self.q,source="SemanticClaims.question"),code=2)
        self.assertIsNone(r)
        self.call("semantic","SemanticCases",A,"q.json",code=2)
        self.run_pair(extra=("--expect",Q),code=2)

    def test_goals_cannot_be_substituted(self):
        r=self.run_pair(q=dict(self.b,source=B),b=dict(self.q,source=Q))
        self.assertEqual(r["binding"]["code"],"SEMANTIC_SHAPE")

    def test_declared_objective_does_not_read_model(self):
        scope=SCOPE+("--scope","SemanticCases","--allow-external","Foreign")
        def lock(source,target,file):
            self.call("freeze","Controls","Controls."+source,file,"--as",target,*SCOPE,
                      "--scope","SemanticCases")
            return json.loads((self.root/file).read_text(encoding="utf-8"))
        a="Controls.irrelevantAnswer"
        c="Controls.irrelevantProof"
        r=self.run_pair(module="Controls",scope=scope,answer=a,cert=c,
                        q=lock("irrelevantQuestion",a,"iq.json"),
                        b=lock("irrelevantRequest",c,"ib.json"))
        self.assertEqual(r["binding"]["code"],"SEMANTIC_OBJECTIVE")

    def test_transitive_axioms_are_checked_on_both_targets(self):
        for name,code in [("assumed","CUSTOM_AXIOM"),("admitted","SORRY")]:
            with self.subTest(name=name):
                r=self.run_pair(module="Controls",answer="Controls."+name+"Answer",
                    cert="Controls."+name,scope=SCOPE+("--scope","SemanticCases","--allow-external","Foreign"))
                self.assertEqual(r["binding"]["code"],"BOUND")
                for k in ["answer","certificate"]:
                    self.assertIn(code,[f["code"] for f in r[k]["findings"]])

    def test_no_policy_cross_credit(self):
        r=self.run_pair(b=dict(self.b,required=["SemanticAudit.recover"]))
        self.assertIn("MISSING_REQUIRED",[f["code"] for f in r["certificate"]["findings"]])
        self.assertIn("SemanticAudit.recover",r["answer"]["active"])

    def test_malformed_contract_is_not_negative_evidence(self):
        self.run_pair(b=dict(self.b,unknownPolicy=True),code=2)


if __name__=="__main__":
    unittest.main()
