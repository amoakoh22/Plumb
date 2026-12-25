## Summary

<!-- Briefly describe what this PR changes and why. Link related issues (e.g., Closes #12). -->

## Domain(s) Affected

- [ ] Architecture / BIM (`IFC4` / `IfcOpenShell`)
- [ ] Robotics / Mechanical (`STEP` / `build123d` / `URDF` / `MuJoCo`)
- [ ] Verification Gate / Schemas / Agent Evals
- [ ] Governance / Security / CI / Documentation

## Mandatory 4-Stage Verification Proof

- [ ] **Stage A:** Formal `spec.json` validated against `schemas/*.schema.json`
- [ ] **Stage B:** Parametric generator executes deterministically via `uv run`
- [ ] **Stage C:** Automated verification passes with **0 errors** (`0.0 mm³` clash, watertight solids, tolerance compliance, `ifcopenshell.validate --rules` / `BRepCheck_Analyzer` / `MuJoCo`)
- [ ] **Stage D / Evals:** `uv run plumb eval` achieves **100% defect precision & recall** (0 false passes, 0 false fails)
- [ ] **Code Quality & Ledger:** `uv run ruff check .` and `uv run pytest` pass; `LEDGER.md` / `CHANGELOG.md` updated if applicable

### Verification Output

```text
<!-- Paste exact verification command output showing 0 errors -->
```
