# Contributing to Plumb

Thank you for your interest in **Plumb**! Plumb is built on a single non-negotiable engineering principle:

> **Zero AI slop.** Every 3D CAD/BIM or robotics output must be parametric, dimensionally exact, and mathematically proven by deterministic code before it is accepted.

---

## Development Setup

Plumb uses [`uv`](https://docs.astral.sh/uv/) and Python `3.11`–`3.12` for clean, reproducible environments.

```bash
git clone https://github.com/amoakoh22/Plumb.git
cd Plumb
uv sync --extra dev
```

Verify your installation by running the full local verification suite:

```bash
uv run ruff check .
uv run pytest
uv run plumb eval
uv run python benchmarks/run_benchmarks.py
```

---

## The Mandatory 4-Stage Verification Gate

Every new geometry module, PoC, or verifier contribution **must** satisfy all four stages:

1. **Stage A (`spec.json`):** Define exact units, coordinate frame, tolerances, schema/entity requirements, and mating constraints validated against a JSON Schema in `schemas/`.
2. **Stage B (`generate.py`):** Emit deterministic, parametric B-Rep (`build123d`/OCCT) or native openBIM (`IfcOpenShell`) geometry. Never check in unrepeatable GUI exports or unverified raw meshes.
3. **Stage C (`verify.py`):** Re-import exported files from disk (`.ifc`, `.step`, `.stl`, `.urdf`) and prove topological validity, dimensional tolerance compliance, schema compliance (`ifcopenshell.validate --rules`), mass/inertia positivity, and `0.0 mm³` unintended clash.
4. **Stage D (Benchmarks & Adversarial Evals):** Add at least one online/standard reference check and at least one negative/tamper eval case in `src/plumb/evals.py` proving your verifier rejects injected defects.

---

## Pull Request Workflow

1. Fork or create a feature branch from `main` using a descriptive name (`feat/...`, `fix/...`, `docs/...`, `chore/...`).
2. Follow [Conventional Commits](https://www.conventionalcommits.org/) for commit messages (`feat(bim): ...`, `fix(robotics): ...`).
3. Update `LEDGER.md` and `CHANGELOG.md` for user-facing or architectural changes.
4. Ensure all local checks pass with **0 errors**:
   - `uv run ruff check .`
   - `uv run pytest`
   - `uv run plumb eval`
5. Open a Pull Request using the PR template and paste the verification proof output.

## Licensing & DCO

All contributions to Plumb are licensed under the [Apache License 2.0](LICENSE). By submitting a pull request, you certify that you have the right to contribute the work under Apache-2.0.
