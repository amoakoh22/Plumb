# ADR 0001: Deterministic B-Rep (`build123d`/OCCT) + Native OpenBIM (`IfcOpenShell`) Core Stack

- **Status:** Accepted
- **Date:** 2026-12-25
- **Decision Makers:** Plumb Maintainers

## Context

Most AI 3D generation pipelines emit unverified triangle-mesh blobs (`STL`/`OBJ`/`GLB`) or drive GUI applications via unauthenticated RPC sockets. Neither approach meets construction-ready BIM handoff standards (`IFC4` schema + EXPRESS rules) or precision mechanical/robotics tolerances (`±0.01 mm` B-Rep `STEP`, analytical hole concentricity, valid inertia tensors, zero self-collision).

## Decision

Plumb adopts a **100% Python, headless, PyPI-installable (`uv`) core stack**:

1. **Mechanical / Robotics Geometry:** `build123d` (OpenCASCADE / `nanocct` B-Rep kernel) for exact analytical surfaces, native `STEP`/`STL` export, `BRepCheck_Analyzer` topological validity, and exact mass/inertia tensors.
2. **Architecture / BIM:** `IfcOpenShell` (`0.9.x`) for native `IFC4`/`IFC4X3` authoring (`ifcopenshell.api`), geometry tessellation (`ifcopenshell.geom`), and official schema + EXPRESS WHERE-rule validation (`ifcopenshell.validate --rules`).
3. **Volumetric & Physics Verification:** `Manifold3D` + `trimesh` for exact watertightness and pairwise boolean clash volume (`0.0 mm³`), plus headless `MuJoCo` for `URDF` compilation, inertia positivity, and forward-kinematics verification.
4. **Optional Downstream Bridges:** GUI MCP servers (`ifcmcp`, `build123d-mcp`, FreeCAD/Blender/Pascal bridges) are treated strictly as optional adapter layers — never required by CI or the core verification gate.

## Consequences

- **Positive:** Sub-10-second reproducible `uv sync` installs on Linux/macOS/Windows; zero GUI/X11 dependencies in CI; mathematical proof of dimensional accuracy and clash freedom; defense-in-depth against GUI bridge code-injection CVEs.
- **Trade-offs:** Downstream proprietary format conversions (e.g., `.dwg` via `ODAFileConverter` or `.fcstd` via FreeCAD) remain optional plug-in steps rather than core dependencies.
