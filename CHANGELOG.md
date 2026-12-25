# Changelog

All notable changes to **Plumb** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Planned
- Multi-room & multi-storey IFC4 parametric layouts with windows, structural columns/beams, and `IfcTester` IDS rule packs.
- Multi-link articulated robotics assemblies (2-DOF/6-DOF arms & parallel grippers) with full MuJoCo joint-limit sweep self-collision verification.
- 2D construction drawing (`DXF`) projection via `ezdxf` from verified IFC4 & STEP geometry.
- Optional MCP adapter wrappers (`ifcmcp` / `build123d-mcp`) gated behind Stage C verification.

## [0.1.0] - 2026-12-25

### Added
- **Core Verification Engine (`src/plumb/`):**
  - Strict Stage A JSON Schema contracts (`schemas/bim_spec.schema.json`, `schemas/robotics_spec.schema.json`).
  - Deterministic IFC4 BIM verifier (`src/plumb/bim_verifier.py`) with `ifcopenshell.validate --rules`, GUID/spatial/Pset audits, `ifcopenshell.geom` dimensional & net-volume void checks, and exact `Manifold3D` pairwise clash detection (`0.0 mm³`).
  - Deterministic Robotics/Mechanical verifier (`src/plumb/robotics_verifier.py`) performing disk round-trip STEP B-Rep checks, differential-geometry concave hole detection, concentricity & bolt-pattern spacing audits (`±0.01 mm`), inertia tensor positive-definiteness checks, OCCT mating motor clash detection (`0.0 mm³`), watertight STL consistency, and headless `MuJoCo` URDF compilation.
  - CLI entrypoint (`plumb verify`, `plumb eval`).
- **Dual-Domain Verified PoCs:**
  - PoC 1 (`pocs/arch_room_module/`): Parametric IFC4 room module (4 butt-jointed walls, floor & roof slabs, voided door opening + filled `IfcDoor`) passing 24/24 checks (`0 errors`).
  - PoC 2 (`pocs/robotics_nema17_bracket/`): Parametric NEMA-17 L-bracket (`STEP` + `STL` + `URDF`) passing 17/17 checks (`0 errors`).
- **Stage D Online Benchmarks (`benchmarks/run_benchmarks.py`):**
  - Official `buildingSMART/Sample-Test-Files` IFC4 validation benchmark.
  - NEMA ICS-16 catalog envelope clearance check across 34/40/48/60 mm motors.
- **Agent Verification & Adversarial Eval Suite (`src/plumb/evals.py`):**
  - 10-case benchmark (2 golden + 8 injected-defect adversarial cases) enforcing 100% defect precision & recall (`0` false passes, `0` false fails).
- **Phase 3 Reusable Skill (`skills/plumb-verified-cad/`):**
  - Packaged spec-driven 4-stage CAD/BIM/robotics verification skill with templates and runner docs.
- **Enterprise Open-Source Governance & Security:**
  - `SECURITY.md`, `CODE_OF_CONDUCT.md`, `CONTRIBUTING.md`, `GOVERNANCE.md`, `SUPPORT.md`, `LEDGER.md`, `docs/adr/0001-deterministic-brep-and-ifc4-core.md`.
  - GitHub Actions CI (`ci.yml`), CodeQL SAST (`codeql.yml`), OpenSSF Scorecard (`scorecard.yml`), Dependency Review (`dependency-review.yml`), Dependabot (`dependabot.yml`), `CODEOWNERS`, PR template, and structured YAML Issue Forms.
