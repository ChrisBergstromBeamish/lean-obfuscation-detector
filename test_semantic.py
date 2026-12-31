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

# The expansion keeps k < n for the input and forgets it for the answer.
SPLIT = """import SemanticAudit
open SemanticAudit
def compact : Model Nat Nat := ⟨fun n => 0 < n, fun n _ => 0 < n, fun _ _ h => h⟩
def expanded : Model Nat Nat := project (fun n k : Nat => k < n) (fun _ k y => y = k)
def objective (m : Model Nat Nat) : Prop := ∀ n, m.domain n → m.graph n (n + 7)
def question : Prop := objective compact
def obligation : Prop := Certified compact expanded objective
def silent : Model Nat Nat := ⟨fun _ => True, fun _ _ => False, fun _ _ h => h.elim⟩
theorem some_lt (n : Nat) : 0 < n ↔ ∃ k, k < n := ⟨fun h => ⟨0, h⟩, fun ⟨_, h⟩ => Nat.zero_lt_of_lt h⟩
theorem cert : Certified compact expanded objective :=
  ⟨⟨1, Nat.one_pos⟩, ⟨silent, fun h => h 0 True.intro⟩,
   ⟨some_lt, fun n y => ⟨fun h => ⟨(some_lt n).mp h, y, rfl⟩, fun h => (some_lt n).mpr h.1⟩⟩,
   fun n h => ⟨h, n + 7, rfl⟩⟩
theorem answer : objective compact := recover cert
"""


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
import SemanticLaws
import Foreign
open SemanticAudit SemanticClaims
namespace Controls
theorem assumed : Certified compact expanded objective := hidden
theorem assumedAnswer : objective compact := recover assumed
theorem admitted : Certified compact expanded objective := by sorry
theorem admittedAnswer : objective compact := recover admitted
theorem duplicate : Certified compact expanded objective := SemanticCases.certificate
theorem duplicateAnswer : objective compact := recover duplicate
theorem fails : ∃ m : Model Nat Nat, ¬ objective m := SemanticCases.silentFails
-- One model under three further names.
def twin : Model Nat Nat := compact
def copied : Model Nat Nat where
  domain n := 0 < n
  graph n y := 0 < n ∧ y = n + 1
  supported _ _ h := h.1
def rebuilt : Model Nat Nat := ⟨fun n => compact.domain n, compact.graph, compact.supported⟩
def twinClaim : Prop := Certified compact twin objective
def copiedClaim : Prop := Certified compact copied objective
def rebuiltClaim : Prop := Certified compact rebuilt objective
theorem twinProof : Certified compact twin objective := SemanticCases.otherCertificate
theorem copiedProof : Certified compact copied objective := SemanticCases.otherCertificate
theorem rebuiltProof : Certified compact rebuilt objective := SemanticCases.otherCertificate
theorem twinAnswer : objective compact := recover twinProof
theorem copiedAnswer : objective compact := recover copiedProof
theorem rebuiltAnswer : objective compact := recover rebuiltProof
-- Lean cannot see through this one. The report has to say what it is built from.
opaque box : { m : Model Nat Nat // m = compact } := ⟨compact, rfl⟩
def boxed : Model Nat Nat := box.1
inductive Row : Nat → Nat → Prop | mk {n y} : compact.graph n y → Row n y
def viaRow : Model Nat Nat := ⟨fun n => 0 < n, Row, fun _ _ (.mk h) => h.1⟩
def viaRowClaim : Prop := Certified compact viaRow objective
theorem viaRowSame : Same compact viaRow := ⟨fun _ => Iff.rfl, fun _ _ => ⟨.mk, fun (.mk h) => h⟩⟩
theorem viaRowProof : Certified compact viaRow objective :=
  ⟨⟨1, Nat.one_pos⟩, fails, viaRowSame, viaRowSame.equal ▸ SemanticCases.independent⟩
theorem viaRowAnswer : objective compact := recover viaRowProof
def boxedClaim : Prop := Certified compact boxed objective
theorem boxedProof : Certified compact boxed objective := by
  show Certified compact box.1 objective
  rw [box.2]
  exact SemanticCases.otherCertificate
theorem boxedAnswer : objective compact := recover boxedProof
-- A question that hides behind a helper. Only a placeholder can close it.
def nameOnlyQuestion : Prop := SemanticCases.inNameOnly compact
def nameOnlyRequest : Prop := Certified compact expanded SemanticCases.inNameOnly
theorem nameOnlyProof : Certified compact expanded SemanticCases.inNameOnly := by sorry
theorem nameOnlyAnswer : SemanticCases.inNameOnly compact := recover nameOnlyProof
-- Input 1 is missing from the model itself, so from any faithful expansion.
def shortTable : Model Nat Nat := SemanticCases.narrow
def shortAdmitsOne : Bool := @decide (shortTable.domain 1) (inferInstanceAs (Decidable (1 < 1)))
def shortQuestion : Prop := objective shortTable
def irrelevant (_ : Model Nat Nat) : Prop := 1 < (2 : Nat)
def irrelevantRequest : Prop := Certified compact expanded irrelevant
def irrelevantQuestion : Prop := irrelevant compact
theorem irrelevantProof : Certified compact expanded irrelevant := by sorry
theorem irrelevantRefused : ¬ Certified compact expanded irrelevant :=
  constant_rejected fun _ _ h => h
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
        self.assertEqual(r["binding"]["expansion"],"not equal by definition")
        self.assertFalse([s for s in r["notChecked"] if "built from" in s])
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
        next(d for d in b["definitions"] if d["name"]=="SemanticClaims.expanded")["valueHash"]="sha256:stale"
        r=self.run_pair(b=b)
        self.assertFalse(r["bridgeSourceMatched"])
        self.assertEqual(r["certificate"]["contract"],"failed")
        self.assertIn("DEFINITION_CHANGED",[f["code"] for f in r["certificate"]["findings"]])

    def test_bad_original_lock(self):
        r=self.run_pair(q=dict(self.q, statementHash="sha256:old"))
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

    def lock(self,source,target,file,*extra):
        out=self.call("freeze","Controls","Controls."+source,file,"--as",target,*SCOPE,
                      "--scope","SemanticCases",*extra)
        return json.loads((self.root/file).read_text(encoding="utf-8")),out

    def controls(self,stem,q=None,code=1):
        a,c="Controls."+stem+"Answer","Controls."+stem+"Proof"
        q=q or self.lock(stem+"Question",a,stem+"_q.json")[0]
        request=stem+("Request" if stem in ("irrelevant","nameOnly") else "Claim")
        return self.run_pair(module="Controls",answer=a,cert=c,q=q,
                             b=self.lock(request,c,stem+"_b.json")[0],
                             scope=SCOPE+("--scope","SemanticCases","--scope","SemanticLaws",
                                          "--allow-external","Foreign"),code=code)

    def test_question_must_depend_on_its_model(self):
        r=self.controls("irrelevant")
        self.assertEqual(r["binding"]["code"],"SEMANTIC_OBJECTIVE")
        # Behind a helper the expression still mentions the model. The
        # certificate then needs a proof that cannot exist.
        r=self.controls("nameOnly")
        self.assertEqual(r["binding"]["code"],"BOUND")
        self.assertIn("SORRY",[f["code"] for f in r["certificate"]["findings"]])

    def test_second_name_is_no_expansion(self):
        for stem in ("twin","copied","rebuilt"):
            with self.subTest(stem=stem):
                r=self.controls(stem,q=self.q)
                self.assertEqual(r["binding"]["code"],"SEMANTIC_IDENTITY")
                self.assertEqual(r["certificate"]["status"],"NO_FLAGS")

    def test_hidden_copy_is_named_as_an_open_question(self):
        for stem in ("boxed","viaRow"):
            with self.subTest(stem=stem):
                r=self.controls(stem,q=self.q,code=0)
                self.assertEqual(r["binding"]["expansion"],"not equal by definition")
                self.assertIn("The expansion is built from the compact model itself.",r["notChecked"])

    def test_project_with_another_library_is_refused(self):
        # A project may still carry the file of 0.3.0, or an edited one.
        source=(BASE/"SemanticAudit.lean").read_text(encoding="utf-8")
        field="  refutable : ∃ m : Model I O, ¬ objective m\n"
        self.assertEqual(source.count(field),1)
        ignores="""import SemanticAudit
open SemanticAudit
def compact : Model Nat Nat := ⟨fun n => 0 < n, fun n y => 0 < n ∧ y = n, fun _ _ h => h.1⟩
def expanded : Model Nat Nat := ⟨fun n => n ≠ 0, fun n y => n ≠ 0 ∧ y = n, fun _ _ h => h.1⟩
def dropsModel (_ : Model Nat Nat) : Prop := 1 < 2
def objective (m : Model Nat Nat) : Prop := dropsModel m
def question : Prop := objective compact
def obligation : Prop := Certified compact expanded objective
theorem cert : Certified compact expanded objective :=
  ⟨⟨1, Nat.one_pos⟩, %s⟨fun _ => Nat.pos_iff_ne_zero, fun _ _ => and_congr_left' Nat.pos_iff_ne_zero⟩, Nat.lt_succ_self 1⟩
theorem answer : objective compact := recover cert
"""
        old=source.replace(field,"").replace("⟨_, _, equivalence","⟨_, equivalence")
        # In the last one a hidden value may satisfy the guard and another the row.
        split=source.replace("graph i o := ∃ w, valid i w ∧ row i w o","graph i o := (∃ w, valid i w) ∧ ∃ w, row i w o")
        split=split.replace("""    obtain ⟨w, hw, _⟩ := proof
    exact ⟨w, hw⟩
""","    exact proof.1\n")
        self.assertNotIn("obtain ⟨w, hw, _⟩",split)
        for name,text,extra in [("old",old,""),("edited",source.replace(field,"  refutable : True\n"),"trivial, "),
                                ("split",split,None)]:
            with self.subTest(name=name):
                d=self.root/name; d.mkdir()
                env=dict(self.env,LEAN_PATH=str(d))
                def run(*args,code=0):
                    p=subprocess.run([str(a) for a in args],cwd=d,env=env,text=True,encoding="utf-8",
                                     capture_output=True,timeout=120)
                    self.assertEqual(p.returncode,code,(p.stdout[:900],p.stderr[:600]))
                    return p.stdout
                for m,src in [("SemanticAudit",text),("Project",SPLIT if extra is None else ignores%extra)]:
                    (d/(m+".lean")).write_text(src,encoding="utf-8")
                    run("lean","-o",m+".olean",m+".lean")
                for s,t,f in [("question","answer","q.json"),("obligation","cert","b.json")]:
                    run(EXE,"freeze","Project",s,f,"--as",t,"--scope","SemanticAudit")
                r=json.loads(run(EXE,"semantic","Project","answer","q.json","b.json",
                                 "--scope","SemanticAudit","--json",code=1))
                self.assertEqual(r["binding"]["code"],"SEMANTIC_LIBRARY")
                # Nothing else in the report gives the project away.
                self.assertEqual((r["answer"]["status"],r["certificate"]["status"]),("NO_FLAGS","NO_FLAGS"))

    def test_boundary_inputs_expose_a_case_missing_from_both(self):
        A1="SemanticClaims.admitsOne"
        self.call("freeze","SemanticClaims",Q,"probe.json","--as",A,"--scope","SemanticAudit","--probe",A1)
        q=json.loads((self.root/"probe.json").read_text(encoding="utf-8"))
        r=self.run_pair(q=q,code=0)
        self.assertTrue(r["answer"]["probes"][0]["observed"]["result"])
        self.assertFalse([s for s in r["notChecked"] if "--probe" in s])
        r=self.run_pair(code=0)
        self.assertTrue([s for s in r["notChecked"] if "--probe" in s])
        spec,out=self.lock("shortQuestion","Controls.x","short.json","--probe","Controls.shortAdmitsOne")
        self.assertIn("Controls.shortAdmitsOne is false",out)
        self.assertFalse(spec["probes"][0]["result"])

    def test_old_fingerprints_are_refused(self):
        weak={k:v for k,v in self.q.items() if k!="probes"}
        self.run_pair(q=dict(weak,schema=1),code=2)
        self.run_pair(q=dict(self.q,statementHash="12345"),code=2)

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
