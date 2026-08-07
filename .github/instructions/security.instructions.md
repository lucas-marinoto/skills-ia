---
applyTo: "jarvis/security/**,jarvis/toolbox/actions/**,jarvis/core/checkpoint.py,jarvis/core/audit.py"
---

# Security-sensitive Jarvis code


Treat changes here as security changes. Preserve least privilege, workspace
containment, approval boundaries, secret redaction, targeted rollback and
structured failure behavior. Add a regression test for every security bug fixed.


When adding a local mutation that changes source outside `write_file`/`edit_file`,
return structured `metadata.changed_files` and extend `ChangeJournal` coverage.
Do not allow generic shell execution to bypass mutation tracking.
