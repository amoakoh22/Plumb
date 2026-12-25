---
name: plumb-verified-cad
description: Spec-driven, mathematically verified parametric CAD/BIM (IFC4 via IfcOpenShell) and robotics/mechanical (B-Rep STEP + STL + MuJoCo URDF via build123d/OCCT) engineering workflow. Use whenever creating, modifying, or verifying precision 3D architecture modules or mechanical/robotics parts where zero-slop dimensional accuracy, schema compliance, and clash-free proof are mandatory.
---

# Plumb Verified CAD/BIM & Robotics Skill

Use this skill to produce **construction-ready IFC4 BIM geometry** and **precision B-Rep STEP/URDF mechanical/robotics parts** gated by deterministic mathematical, schema, and physics proofs. Never emit raw unverified triangle meshes as primary engineering deliverables.

---

## Core Toolchain (Headless Python 3.11–3.12 via `uv`)

```bash
uv sync --extra dev
```

- **Architecture / BIM:** `ifcopenshell` (`ifcopenshell.api`, `ifcopenshell.geom`, `ifcopenshell.validate --rules`)
- **Mechanical / Robotics B-Rep:** `build123d` (OpenCASCADE / `nanocct` B-Rep kernel)
- **Volumetric & Physics Verification:** `manifold3d`, `trimesh`, `numpy`, `mujoco`, `jsonschema`

---

## Mandatory 4-Stage Verification Pipeline

### Stage A: Formal Specification (`spec.json`)
Author and validate the engineering contract **before** writing geometry code:
- Architecture BIM schema: `references/bim_spec.schema.json`
- Robotics / Mechanical schema: `references/robotics_spec.schema.json`
- Specify exact units (`mm`), right-handed Z-up coordinate conventions, dimensional tolerances (`±0.01 mm`), concentricity (`≤ 0.001 mm`), max clash volume (`0.0 mm³`), and required IFC4/URDF outputs.

### Stage B: Parametric Code Generation (`generate.py`)
- **Architecture (IFC4):**
  - Build explicit spatial hierarchy: `IfcProject -> IfcSite -> IfcBuilding -> IfcBuildingStorey`.
  - Assign metric `MILLIMETRES` units via `ifcopenshell.api.run("unit.assign_unit", ...)` and pass `is_si=False` when placing elements in millimeters.
  - Butt-joint perpendicular walls cleanly so corner overlap equals `0.0 mm³`.
  - Link every opening with `feature.add_feature` (`IfcRelVoidsElement`) and every door/window with `feature.add_filling` (`IfcRelFillsElement`) plus `Pset_*Common`.
- **Robotics / Mechanical (STEP + STL + URDF):**
  - Construct true B-Rep solids with `build123d`; export deterministic `.step` (`bd.Unit.MM`), watertight downstream `.stl`, and SI `.urdf` (`scale="0.001 0.001 0.001"`, `<compiler fusestatic="false"/>`, exact OCCT mass, CoM, and inertia tensor).

### Stage C: Mathematical & Programmatic Proof (`verify.py` / `plumb verify`)
Always re-import exported files from disk (never trust in-memory shapes alone):

```bash
# Architecture IFC4 verification
uv run plumb verify --domain bim --spec <spec.json> --artifact <model.ifc>
uv run python -m ifcopenshell.validate --rules <model.ifc>

# Robotics STEP + STL + URDF verification
uv run plumb verify --domain robotics --spec <spec.json> --artifact <part.step> --stl <part.stl> --urdf <part.urdf>
```

Required proofs (0 errors to pass):
1. **BIM:** `ifcopenshell.validate(..., express_rules=True)` = `0 errors`; unique 22-char GUIDs; zero orphaned elements; required `Pset_*Common`; watertight solids; exact wall/slab/opening dimensions; net wall volume = `gross - opening_void`; `0.0 mm³` pairwise `Manifold3D` clash across walls, slabs, and doors.
2. **Robotics:** `is_valid=True`, `is_manifold=True`, `1` solid, `1` closed shell; differential-geometry concave-hole extraction (`dot(normal, to_axis) > 0`, excluding convex fillets); bore & bolt diameters, hole-to-hole sides & diagonals (`±0.01 mm`), pilot-to-bolt concentricity (`≤ 0.001 mm`); symmetric positive-definite inertia tensor; `0.0 mm³` OCCT boolean clash against mating reference motor envelope; watertight STL volume match (`< 0.1%`); clean headless `MuJoCo` URDF compile & finite `mj_forward`.

### Stage D: Benchmarks & Adversarial Evals
Run the online reference benchmarks and 10-case positive/adversarial eval suite before merging or releasing:

```bash
bash skills/plumb-verified-cad/scripts/verify_gate.sh
```

---

## Operating Rules
- **Show Proof, Not Promises:** Always print exact verification output, measured values, and `0 errors`.
- **Fail Loudly:** On any tolerance drift (`> 0.01 mm`), schema error, or non-zero clash volume, halt, diagnose the geometric/schema root cause, fix the generator, and re-run the entire gate.
