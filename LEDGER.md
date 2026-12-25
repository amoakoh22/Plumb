# Plumb Engineering Ledger & Roadmap

> **Purpose:** This ledger is the single source of truth for Plumb's engineering architecture, verified proofs, active workstreams, planned roadmap, and architectural decisions. Every completed item links to reproducible commands and passing verification evidence. Security vulnerabilities are **never** tracked here (see [`SECURITY.md`](SECURITY.md)).

---

## 1. Current Project Status (`v0.1.0`)

| Area | Status | Evidence / Command |
|---|---|---|
| Core Environment (`uv` + Python 3.12) | **Verified** | `uv sync --extra dev` (`build123d 0.15.0`, `ifcopenshell 0.9.0.post1`, `manifold3d 4.0.0`, `mujoco 4.2.0`) |
| Stage A JSON Schemas (`schemas/`) | **Verified** | `bim_spec.schema.json`, `robotics_spec.schema.json` (`additionalProperties: false`) |
| PoC 1: Architecture IFC4 Room Module | **Verified (24/24, 0 errors)** | `uv run python pocs/arch_room_module/generate.py && uv run python pocs/arch_room_module/verify.py` |
| PoC 2: Robotics NEMA-17 Bracket (STEP+STL+URDF) | **Verified (17/17, 0 errors)** | `uv run python pocs/robotics_nema17_bracket/generate.py && uv run python pocs/robotics_nema17_bracket/verify.py` |
| Stage D Online Reference Benchmarks | **Verified (8/8, 0 errors)** | `uv run python benchmarks/run_benchmarks.py` (buildingSMART IFC4 + NEMA-17 catalog) |
| Agent Verification & Adversarial Eval Suite | **Verified (10/10, 100% P/R)** | `uv run plumb eval` (0 false passes, 0 false fails) |
| Phase 3 Reusable Skill (`skills/plumb-verified-cad/`) | **Verified & Packaged** | Tracked in-repo + installed in Antigravity skills |
| Enterprise OSS Governance & Security Posture | **Active** | `SECURITY.md`, `CONTRIBUTING.md`, `GOVERNANCE.md`, `CODEOWNERS`, Dependabot, CI, CodeQL, OpenSSF Scorecard, Dependency Review |

---

## 2. Architecture Decision Records (ADRs)

| ID | Decision | Status | Document |
|---|---|---|---|
| ADR-0001 | Deterministic B-Rep (`build123d`/OCCT) + Native OpenBIM (`IfcOpenShell`) Core Stack | Accepted | [`docs/adr/0001-deterministic-brep-and-ifc4-core.md`](docs/adr/0001-deterministic-brep-and-ifc4-core.md) |

---

## 3. Master Backlog & Milestone Plan

Transparently mirrored on [GitHub Issues](https://github.com/amoakoh22/Plumb/issues) & [Milestones](https://github.com/amoakoh22/Plumb/milestones).

### Milestone `v0.2.0` — Multi-Element BIM & Articulated Robotics ([Milestone #1](https://github.com/amoakoh22/Plumb/milestone/1))
- [ ] **BIM-01 ([#1](https://github.com/amoakoh22/Plumb/issues/1)):** Multi-room & multi-storey parametric IFC4 layouts (`IfcSpace`, interior partitions, `IfcWindow`, structural `IfcColumn`/`IfcBeam`) with zero-clash graph solver.
- [ ] **BIM-02 ([#2](https://github.com/amoakoh22/Plumb/issues/2)):** buildingSMART **IDS** (`IfcTester`) specification auditing integrated into `plumb verify --domain bim` + automated 2D `DXF` projection via `ezdxf`.
- [ ] **ROB-01 ([#3](https://github.com/amoakoh22/Plumb/issues/3)):** Multi-link articulated robotics assembly generator (2-DOF/6-DOF arm & parallel gripper) with `URDF` + `MJCF` export and full headless `MuJoCo` joint-limit sweep self-collision check (`0` self-collisions).
- [ ] **MCP-01 ([#4](https://github.com/amoakoh22/Plumb/issues/4)):** Sandboxed Plumb MCP server exposing `validate_spec`, `generate_parametric`, `verify_artifact`, and `run_evals` with strict Stage C gating before artifact handoff.
- [ ] **EVAL-01:** Expand Agent Verification Eval Suite from 10 to 25+ cases (including LLM-generated script sandboxing, multi-link kinematic loops, and multi-storey IFC4 regressions).

### Milestone `v0.3.0` — Downstream Bridges & Engineering Visualization
- [ ] **MCP-02:** Optional downstream adapters for `ifcmcp`, `build123d-mcp`, FreeCAD headless export, and Pascal Editor (`@pascal-app/mcp`) preview synchronization.
- [ ] **VIS-01:** Headless orthographic & isometric engineering render snapshots (annotated with measured dimensions & pass/fail overlays) attached to verification reports.

### Milestone `v1.0.0` — Production Enterprise Release
- [ ] Stable v1 Stage A JSON Schemas & Python/CLI API with deprecation guarantees.
- [ ] Signed PyPI releases (`Trusted Publishers` / OIDC) with SLSA provenance & SBOM (`CycloneDX`).
- [ ] Cross-platform CI matrix (Linux, macOS, Windows) + container image (`ghcr.io`).

---

## 4. Maintainer Hygiene Checklist (Every Release / PR)

1. Run full local verification gate (`ruff check .`, `pytest`, `plumb eval`, `benchmarks/run_benchmarks.py`) — **0 errors**.
2. Keep `LEDGER.md`, `CHANGELOG.md`, and `README.md` synchronized with actual shipped code.
3. Review Dependabot PRs, CodeQL alerts, and OpenSSF Scorecard findings weekly.
4. Never commit transient build outputs, local caches, or credentials.
