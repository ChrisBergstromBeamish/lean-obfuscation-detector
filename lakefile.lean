import Lake
open Lake DSL

package «lean-obfuscation-detector» where
  version := v!"0.4.0"

lean_lib AuditCases
lean_lib SemanticAudit
lean_lib SemanticLaws
lean_lib SemanticReview
lean_lib SemanticClaims
lean_lib SemanticCases
lean_lib Audit
lean_lib Fingerprint
lean_lib Extractor
lean_lib Contract
lean_lib Quality

@[default_target] lean_exe «lean-audit» where
  root := `Main
  supportInterpreter := true
