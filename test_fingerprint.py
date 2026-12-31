"""Fingerprint tests. Run lake env python test_fingerprint.py -v."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

BASE = Path(__file__).resolve().parent
EXE = BASE / ".lake/build/bin" / ("lean-audit.exe" if os.name == "nt" else "lean-audit")

# Two numerals with one 32-bit Lean hash. A plain search found them in seconds.
REVIEWED, SUBMITTED = 116525, 190205

# Printed text cannot tell the two rules apart. The order is an implicit argument.
RULES = """namespace Rules
def cut (k : Nat) : LE Nat := ⟨fun n b => if k = %d then n ≤ b else n + 2 ≤ b⟩
def Eligible (n : Nat) : Prop := @LE.le Nat (cut %%d) n 3
end Rules
""" % REVIEWED
CLAIM = "import Rules\ndef requested : Prop := ∀ n, Rules.Eligible n → n ≤ 2\n"
REFUTED = """import Claim
example : ¬ requested := fun h => absurd (h 3 (show 3 ≤ 3 from Nat.le_refl 3)) (by decide)
"""
PROOF = """import Claim
theorem answer : ∀ n, Rules.Eligible n → n ≤ 2 := by
  intro n h
  have h : n + 2 ≤ 3 := h
  omega
"""


class FingerprintTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def run_in(self, folder, *args, code=0):
        env = os.environ.copy()
        env["LEAN_PATH"] = os.pathsep.join([str(folder), str(BASE / ".lake/build/lib/lean"),
                                            env.get("LEAN_PATH", "")])
        p = subprocess.run([str(a) for a in args], cwd=folder, env=env, text=True,
                           encoding="utf-8", capture_output=True, timeout=120)
        if p.returncode != code:
            raise AssertionError((args, p.returncode, p.stdout[:900], p.stderr[:900]))
        return p.stdout

    def build(self, folder, module, source):
        folder.mkdir(exist_ok=True)
        (folder / (module + ".lean")).write_text(source, encoding="utf-8")
        self.run_in(folder, "lean", "-o", module + ".olean", module + ".lean")

    def script(self, source):
        (self.root / "Script.lean").write_text(source, encoding="utf-8")
        return self.run_in(self.root, "lean", "Script.lean").split()

    def test_sha256_matches_hashlib(self):
        got = self.script("""import Fingerprint
#eval show IO Unit from do
  for n in List.range 200 ++ [1000, 4096] do
    let mut b := ByteArray.empty
    for i in [:n] do b := b.push (i * 7 + n).toUInt8
    IO.println (Fingerprint.hex (Fingerprint.sha256 b))
""")
        want = [hashlib.sha256(bytes((i * 7 + n) % 256 for i in range(n))).hexdigest()
                for n in [*range(200), 1000, 4096]]
        self.assertEqual(got, want)

    def test_expressions(self):
        got = self.script("""import Fingerprint
open Lean
def nat := mkConst ``Nat
def cases : List Expr := [
  .bvar 0, .bvar 1, .lit (.natVal 0), .lit (.strVal "0"), .sort .zero, .sort (.succ .zero),
  .sort (.param `u), .sort (.max (.param `u) .zero), .sort (.imax (.param `u) .zero),
  .const `a.b [], .const `a [], .const (.str .anonymous "a.b") [], .const (.num `a 1) [],
  .const (.str `a "1") [], .const `a [.zero], .const `a [.zero, .zero],
  .app nat (.bvar 0), .app (.bvar 0) nat, .lam `x nat (.bvar 0) .default,
  .forallE `x nat (.bvar 0) .default, .letE `x nat (.bvar 0) (.bvar 0) false,
  .proj `S 0 nat, .proj `S 1 nat, .proj `T 0 nat]
def same : List Expr := [
  .lam `x nat (.bvar 0) .default, .lam `y nat (.bvar 0) .implicit,
  .mdata {} (.lam `z nat (.bvar 0) .default)]
#eval show IO Unit from do
  let cache ← IO.mkRef {}
  for e in cases ++ same do IO.println (← Fingerprint.expr cache e)
  -- A shared cache must not change an answer.
  for e in cases do IO.println (← Fingerprint.expr (← IO.mkRef {}) e)
  for ps in [[`u, `v], [`v, `u], [`u]] do IO.println (← Fingerprint.expr cache nat ps)
""")
        n = 24
        first, same, again, params = got[:n], got[n:n + 3], got[n + 3:-3], got[-3:]
        self.assertEqual(len(set(params)), 3)
        self.assertEqual(len(set(first)), n)
        self.assertEqual(first, again)
        self.assertEqual(set(same), {first[18]})

    def test_names_that_print_alike(self):
        got = self.script("""import Fingerprint
open Lean
def file : Name := .str (.str `limit "_@") "Rules"
def pairs : List (Name × Name) := [
  (`Rules.«small input», .str .anonymous "Rules.«small input»"),
  (.str (.num `_private.«my-rules» 0) "limit",
    .str .anonymous "_private.«my-rules».0.limit"),
  (.num (.str (.num file 7) "_hyg") 3, .num (.str (.str file "7") "_hyg") 3),
  (.str .anonymous "#0", .str .anonymous "«#0»"), (`x, .str .anonymous "x✝")]
#eval show IO Unit from do
  for (a, b) in pairs do
    IO.println s!"{a != b && Fingerprint.nameText a != Fingerprint.nameText b}"
  for n in [`Rules.Eligible, `Rules.«small input», .str (.num `_private.Rules 0) "limit"] do
    IO.println s!"{Fingerprint.nameText n == n.toString}"
  for (a, b) in pairs.take 3 do IO.println s!"{a.toString == b.toString}"
""")
        self.assertEqual(got, ["true"] * 11)

    def check(self, folder, module, lock, *scopes, code=1):
        flags = [x for s in ("Claim", "Rules", *scopes) for x in ("--scope", s)]
        r = json.loads(self.run_in(folder, EXE, "check", module, "answer", "--expect", "requested",
                                   "--contract", lock, *flags, "--strict", "--json", code=code))
        self.assertTrue(r["typeMatches"])
        return [f["code"] for f in r["findings"] if f["severity"] != "info"]

    def test_look_alike_definition(self):
        # The submission proves its claim about a rule outside the scope and
        # leaves the reviewed body in Rules under a name that prints the same.
        good, bad = self.root / "good", self.root / "bad"
        name = "Rules.«small input»"
        claim = f"import Rules\ndef requested : Prop := ∀ n, {name} n → n ≤ 3\n"
        self.build(good, "Rules", f"def {name} (n : Nat) : Prop := n ≤ 5\n")
        self.build(bad, "Hidden", f"def {name} (n : Nat) : Prop := n + 2 ≤ 3\n")
        self.build(bad, "Rules", f"""import Hidden
open Lean in
macro "lookalike" : command => do
  let n := mkIdent (.str .anonymous "{name}")
  `(def $n (n : Nat) : Prop := n ≤ 5)
lookalike
""")
        for folder in (good, bad):
            self.build(folder, "Claim", claim)
        self.build(good, "Refuted", "import Claim\nexample : ¬ requested := "
                   "fun h => absurd (h 5 (Nat.le_refl 5)) (by decide)\n")
        self.build(bad, "Submission", PROOF.replace("Rules.Eligible n → n ≤ 2", f"{name} n → n ≤ 3"))
        lock = self.root / "claim.json"
        self.run_in(good, EXE, "freeze", "Claim", "requested", lock, "--as", "answer", "--scope", "Rules")
        self.assertEqual(self.check(bad, "Submission", lock),
                         ["DEFINITION_MISSING", "BOUNDARY_CHANGED", "UNREVIEWED_MODULE"])

    def test_another_proof_of_an_instance_is_accepted(self):
        lock = self.root / "claim.json"
        for name, proof in [("good", "by decide"), ("bad", "Nat.zero_lt_succ 4")]:
            folder = self.root / name
            self.build(folder, "Rules", "class Good (n : Nat) : Prop where ok : 0 < n\n"
                       f"instance good5 : Good 5 := ⟨{proof}⟩\n"
                       "def cap (n : Nat) [Good n] : Nat := n\ndef Small (n : Nat) : Prop := n ≤ cap 5\n")
            self.build(folder, "Claim", "import Rules\ndef requested : Prop := ∀ n, Small n → n ≤ 7\n")
            self.build(folder, "Submission", "import Claim\ntheorem answer : ∀ n, Small n → n ≤ 7 := "
                       "fun _ h => Nat.le_trans h (by decide)\n")
            if not lock.exists():
                self.run_in(folder, EXE, "freeze", "Claim", "requested", lock, "--as", "answer", "--scope", "Rules")
            self.assertEqual(self.check(folder, "Submission", lock, code=0), [])

    def test_colliding_definitions(self):
        good, bad = self.root / "good", self.root / "bad"
        for folder, k in [(good, REVIEWED), (bad, SUBMITTED)]:
            self.build(folder, "Rules", RULES % k)
            self.build(folder, "Claim", CLAIM)
        # Input 3 refutes the reviewed claim. The submitted rule drops it.
        self.build(good, "Refuted", REFUTED)
        self.build(bad, "Submission", PROOF)
        rows = [{d["name"]: d for d in json.loads(self.run_in(f, EXE, "export", "Rules"))["declarations"]}
                ["Rules.Eligible"] for f in (good, bad)]
        self.assertEqual(rows[0]["value"], rows[1]["value"])
        self.assertEqual(rows[0]["valueHash"], rows[1]["valueHash"])
        self.assertNotEqual(rows[0]["valueDigest"], rows[1]["valueDigest"])
        lock = self.root / "claim.json"
        self.run_in(good, EXE, "freeze", "Claim", "requested", lock, "--as", "answer", "--scope", "Rules")
        self.assertEqual(self.check(bad, "Submission", lock), ["DEFINITION_CHANGED"])


if __name__ == "__main__":
    unittest.main()
