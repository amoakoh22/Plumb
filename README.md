<div align="center">

# plumb

**Spec-driven, mathematically verified open-source agent toolkit for parametric CAD/BIM and robotics.**  
*Zero AI slop. Zero unverified triangle-mesh blobs. Every artifact is formally proven before handoff.*

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.11 | 3.12](https://img.shields.io/badge/Python-3.11%20%7C%203.12-3776AB.svg?logo=python&logoColor=white)](https://www.python.org/)
[![Exports: IFC4 | STEP | URDF](https://img.shields.io/badge/Exports-IFC4_%7C_STEP_%7C_URDF-10B981.svg)](#dual-domain-proof-of-concepts)
[![CI](https://github.com/amoakoh22/Plumb/actions/workflows/ci.yml/badge.svg)](https://github.com/amoakoh22/Plumb/actions/workflows/ci.yml)
[![CodeQL](https://github.com/amoakoh22/Plumb/actions/workflows/codeql.yml/badge.svg)](https://github.com/amoakoh22/Plumb/actions/workflows/codeql.yml)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/amoakoh22/Plumb/badge)](https://scorecard.dev/viewer/?uri=github.com/amoakoh22/Plumb)

</div>

---

## Why Plumb?

Most AI 3D generators produce uneditable, non-manifold triangle meshes that architects and mechanical engineers must discard and rebuild from scratch. **Plumb** takes the opposite approach: every building module and mechanical assembly starts from a formal JSON engineering contract (`spec.json`), is synthesized by deterministic parametric Python (`IfcOpenShell` / `build123d` OCCT B-Rep), and must pass an automated **4-Stage Mathematical & Schema Verification Gate** on disk-reimported artifacts before acceptance.

---

## The 4-Stage Verification Gate

```mermaid
flowchart LR
    A["Stage A: Formal Spec<br/>(spec.json + JSON Schema)"] --> B["Stage B: Parametric Code<br/>(IfcOpenShell / build123d)"]
    B --> C["Stage C: Math & Schema Proof<br/>(verify.py on disk artifact)"]
    C --> D["Stage D: Benchmarks & Evals<br/>(buildingSMART / NEMA / Adversarial)"]
    C -- "Fail Loudly (>0 errors)" --> B
```

1. **Stage A — Formal Specification (`spec.json`):** Strict JSON Schema contracts (`schemas/`) lock units (`mm`), coordinate conventions, tolerances (`±0.01 mm`), clearances (`0.0 mm³` clash), and IFC4/URDF requirements before any geometry is created.
2. **Stage B — Parametric Code Generation (`generate.py`):** Clean, version-controlled Python scripts emit native `IFC4` (architecture) or exact OCCT B-Rep `STEP` + watertight `STL` + SI `URDF` (robotics).
3. **Stage C — Mathematical & Programmatic Proof (`verify.py` / `plumb verify`):** Re-opens exported files from disk and verifies:
   - **Architecture (IFC4):** `ifcopenshell.validate(..., express_rules=True)` (`0 errors`), GUID uniqueness, spatial hierarchy, `Pset_*Common`, watertight solids, exact wall/slab/opening dimensions, net volume void subtraction proof, and `0.0 mm³` pairwise `Manifold3D` clash.
   - **Robotics (STEP + STL + URDF):** OCCT `BRepCheck_Analyzer` validity & manifoldness, differential-geometry concave hole detection, exact bore/bolt diameters, hole-to-hole spacings & diagonals (`±0.01 mm`), concentricity (`≤ 0.001 mm`), positive-definite inertia tensor, `0.0 mm³` OCCT boolean clash against standard NEMA-17 motor envelopes, watertight STL volume match, and headless `MuJoCo` URDF compilation.
4. **Stage D — Online Reference Benchmarks & Adversarial Agent Evals:** Validated against official `buildingSMART/Sample-Test-Files` IFC4 models, the NEMA ICS-16 motor catalog, and a 10-case positive + adversarial eval suite (`plumb eval`) proving **100% defect precision and recall (0 false passes, 0 false fails)**.

---

## Quickstart

Plumb uses [`uv`](https://docs.astral.sh/uv/) and Python `3.11`–`3.12` (100% headless, zero GUI bloat):

```bash
git clone https://github.com/amoakoh22/Plumb.git
cd Plumb
uv sync --extra dev
```

### Run & Verify Both PoCs

```bash
# PoC 1: Parametric Architecture Room Module (IFC4)
uv run python pocs/arch_room_module/generate.py
uv run python pocs/arch_room_module/verify.py
uv run python -m ifcopenshell.validate --rules pocs/arch_room_module/outputs/room_module.ifc

# PoC 2: Parametric NEMA-17 Mounting Bracket (STEP + STL + URDF)
uv run python pocs/robotics_nema17_bracket/generate.py
uv run python pocs/robotics_nema17_bracket/verify.py

# Stage D Online Benchmarks (buildingSMART IFC4 + NEMA-17 Catalog)
uv run python benchmarks/run_benchmarks.py

# Agent Verification & Adversarial Eval Suite (10 cases: 2 golden + 8 injected defects)
uv run plumb eval

# Full test & lint suite
uv run ruff check . && uv run pytest
```

---

## Dual-Domain Proof of Concepts

| Domain | Location | Verified Exports | Key Proofs |
|---|---|---|---|
| **Architecture / BIM** | [`pocs/arch_room_module/`](pocs/arch_room_module/) | `room_module.ifc` (`IFC4`) | 24/24 checks (`0 errors`): `ifcopenshell.validate --rules`, 4 butt-jointed 200 mm walls (`0.0 mm³` corner overlap), floor/roof slabs, `900×2100 mm` voided door opening + filled `IfcDoor`, exact net volume proof. |
| **Robotics / Mechanical** | [`pocs/robotics_nema17_bracket/`](pocs/robotics_nema17_bracket/) | `nema17_bracket.step`, `.stl`, `.urdf` | 17/17 checks (`0 errors`): valid manifold OCCT B-Rep, `Ø22.20 mm` pilot bore (`0.000 mm` concentricity error), 4× M3 holes on `31.00×31.00 mm` square (`±0.01 mm`), positive-definite inertia, `0.0 mm³` clash vs NEMA-17 motor envelope, clean headless `MuJoCo` compile. |

---

## Repository Layout

```text
Plumb/
├── schemas/                     # Stage A strict JSON Schemas (BIM & Robotics)
├── src/plumb/                   # Core verification engines, eval suite & CLI
│   ├── contracts.py             # Schema validation & VerificationReport model
│   ├── bim_verifier.py          # IFC4 schema, geometry & Manifold3D clash verifier
│   ├── robotics_verifier.py     # STEP B-Rep, differential-geometry & MuJoCo verifier
│   ├── evals.py                 # 10-case positive + adversarial agent eval suite
│   └── cli.py                   # `plumb verify` and `plumb eval` CLI
├── pocs/
│   ├── arch_room_module/        # PoC 1: Parametric IFC4 Room Module
│   └── robotics_nema17_bracket/ # PoC 2: Parametric NEMA-17 Bracket
├── benchmarks/                  # Stage D online benchmarks (buildingSMART + NEMA-17)
├── skills/plumb-verified-cad/   # Reusable Antigravity Agent Skill & templates
├── tests/                       # Pytest end-to-end & adversarial regression suite
├── docs/adr/                    # Architecture Decision Records
├── LEDGER.md                    # Living engineering ledger & milestone backlog
├── SECURITY.md                  # Private vulnerability reporting & threat model
├── CONTRIBUTING.md              # Contributor workflow & verification gate contract
└── GOVERNANCE.md                # Maintainer governance & SemVer release policy
```

---

## Engineering Ledger, Governance & Security

- **Roadmap & Engineering Ledger:** [`LEDGER.md`](LEDGER.md)
- **Changelog:** [`CHANGELOG.md`](CHANGELOG.md)
- **Contributing:** [`CONTRIBUTING.md`](CONTRIBUTING.md)
- **Governance:** [`GOVERNANCE.md`](GOVERNANCE.md)
- **Security Policy:** [`SECURITY.md`](SECURITY.md) (report vulnerabilities privately via GitHub Security Advisories)
- **License:** [Apache License 2.0](LICENSE)
