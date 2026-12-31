import Lean

/-!
SHA-256 fingerprints of Lean expressions. `Expr.hash` keeps 32 bits, so two
different definitions with one hash can be found in seconds. Here every
subterm is encoded with a tag and the digests of its parts. Binder names,
binder kinds and metadata are left out, and `have` counts as `let`. None of
this changes the meaning to the kernel.
-/
open Lean

namespace Fingerprint

private def k : Array UInt32 := #[
  0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
  0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
  0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
  0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
  0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
  0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
  0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
  0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2]

private def rotr (x n : UInt32) : UInt32 := (x >>> n) ||| (x <<< (32 - n))

private def pad (msg : ByteArray) : ByteArray := Id.run do
  let bits := msg.size.toUInt64 * 8
  let mut data := msg.push 0x80
  for _ in [:(119 - msg.size % 64) % 64] do data := data.push 0
  for i in [:8] do data := data.push (bits >>> (56 - 8 * i).toUInt64).toUInt8
  return data

/-- FIPS 180-4. test_fingerprint.py compares it with Python's hashlib. -/
def sha256 (msg : ByteArray) : ByteArray := Id.run do
  let data := pad msg
  let mut h : Array UInt32 := #[0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
                                0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19]
  for block in [:data.size / 64] do
    let mut w : Array UInt32 := Array.mkEmpty 64
    for i in [:16] do
      let p := block * 64 + 4 * i
      w := w.push ((data[p]!.toUInt32 <<< 24) ||| (data[p + 1]!.toUInt32 <<< 16) |||
                   (data[p + 2]!.toUInt32 <<< 8) ||| data[p + 3]!.toUInt32)
    for i in [16:64] do
      let x := w[i - 15]!
      let y := w[i - 2]!
      let s0 := rotr x 7 ^^^ rotr x 18 ^^^ (x >>> 3)
      let s1 := rotr y 17 ^^^ rotr y 19 ^^^ (y >>> 10)
      w := w.push (w[i - 16]! + s0 + w[i - 7]! + s1)
    let mut (a, b, c, d) := (h[0]!, h[1]!, h[2]!, h[3]!)
    let mut (e, f, g, q) := (h[4]!, h[5]!, h[6]!, h[7]!)
    for i in [:64] do
      let t1 := q + (rotr e 6 ^^^ rotr e 11 ^^^ rotr e 25) + ((e &&& f) ^^^ ((~~~e) &&& g)) + k[i]! + w[i]!
      let t2 := (rotr a 2 ^^^ rotr a 13 ^^^ rotr a 22) + ((a &&& b) ^^^ (a &&& c) ^^^ (b &&& c))
      q := g; g := f; f := e; e := d + t1; d := c; c := b; b := a; a := t1 + t2
    h := #[h[0]! + a, h[1]! + b, h[2]! + c, h[3]! + d, h[4]! + e, h[5]! + f, h[6]! + g, h[7]! + q]
  let mut out := ByteArray.emptyWithCapacity 32
  for x in h do
    for s in [24, 16, 8, 0] do out := out.push (x >>> s).toUInt8
  return out

def hex (b : ByteArray) : String := Id.run do
  let digits := "0123456789abcdef".toList.toArray
  let mut s := ""
  for x in b do s := (s.push digits[(x >>> 4).toNat]!).push digits[(x &&& 15).toNat]!
  return s

-- Every part is tagged and either has a fixed length, a stated length or a
-- closing byte. Different expressions therefore give different input bytes.
private def text (out : ByteArray) (s : String) : ByteArray := Id.run do
  let b := s.toUTF8
  let mut out := out
  for i in [:8] do out := out.push (b.size.toUInt64 >>> (8 * i).toUInt64).toUInt8
  return out ++ b

private def name (out : ByteArray) (n : Name) : ByteArray := (go out n).push 0
where go (out : ByteArray) : Name → ByteArray
  | .anonymous => out
  | .str p s => text ((go out p).push 1) s
  | .num p i => text ((go out p).push 2) (toString i)

/-- A name as text, different for different names. `Name.toString` can print two
    names alike, for example when a part contains a closing quotation mark or
    comes from a macro. A text that does not read back as the same name gets
    the digest of its parts. No readable name ends in a square bracket. -/
def nameText (n : Name) : String :=
  let s := n.toString
  if Syntax.decodeNameLit ("`" ++ s) == some n then s
  else s ++ " [" ++ hex (sha256 (name .empty n)) ++ "]"

private def level (out : ByteArray) : Level → ByteArray
  | .zero => out.push 20
  | .succ l => level (out.push 21) l
  | .max a b => level (level (out.push 22) a) b
  | .imax a b => level (level (out.push 23) a) b
  | .param n => name (out.push 24) n
  | .mvar m => name (out.push 25) m.name

private def tag (t : UInt8) : ByteArray := ByteArray.empty.push t

-- Lean 4.38 adds a third kind of literal. This form compiles with and without it.
private def literal (l : Literal) : ByteArray :=
  if let .natVal n := l then text (tag 10) (toString n)
  else if let .strVal s := l then text (tag 11) s
  else text (tag 14) (reprStr l)

abbrev Cache := Std.HashMap Expr ByteArray

private partial def digest (e : Expr) : StateM Cache ByteArray := do
  if let some d := (← get)[e]? then return d
  let bytes ← match e with
    | .bvar i => pure (text (tag 1) (toString i))
    | .fvar f => pure (name (tag 2) f.name)
    | .mvar m => pure (name (tag 3) m.name)
    | .sort l => pure (level (tag 4) l)
    | .const n ls => pure (ls.foldl level (text (name (tag 5) n) (toString ls.length)))
    | .app f a => pure (tag 6 ++ (← digest f) ++ (← digest a))
    | .lam _ t b _ => pure (tag 7 ++ (← digest t) ++ (← digest b))
    | .forallE _ t b _ => pure (tag 8 ++ (← digest t) ++ (← digest b))
    | .letE _ t v b _ => pure (tag 9 ++ (← digest t) ++ (← digest v) ++ (← digest b))
    | .lit l => pure (literal l)
    | .proj s i b => pure (text (name (tag 12) s) (toString i) ++ (← digest b))
    | .mdata _ b => return ← digest b
  let d := sha256 bytes
  modify (·.insert e d)
  return d

/-- The order of a declaration's universe parameters says which level each
    use fills in, so it belongs to the fingerprint. The cache may be shared
    by all expressions of one run. -/
def expr (cache : IO.Ref Cache) (e : Expr) (params : List Name := []) : BaseIO String := do
  let d ← cache.modifyGet (digest e).run
  return "sha256:" ++ hex (sha256 (params.foldl name (text (tag 13) (toString params.length)) ++ d))

end Fingerprint
