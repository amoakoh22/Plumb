"""Stage B parametric NEMA-17 L-bracket B-Rep generator (STEP + STL + URDF)."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import build123d as bd
import numpy as np

from plumb.contracts import load_and_validate_spec


def build_nema17_bracket_solid(spec: dict[str, Any]) -> bd.Solid:
    """Construct exact parametric B-Rep solid for the NEMA-17 mounting bracket."""
    g = spec["geometry"]
    mi = spec["motor_interface"]
    bm = spec["base_mounting"]

    W = float(g["width_mm"])
    H = float(g["faceplate_height_mm"])
    D = float(g["base_depth_mm"])
    t = float(g["thickness_mm"])
    gt = float(g["gusset_thickness_mm"])
    gl = float(g["gusset_leg_mm"])
    fillet_r = float(g["outer_fillet_mm"])

    zc = float(mi["center_height_mm"])
    pilot_r = float(mi["pilot_bore_diameter_mm"]) / 2.0
    bolt_half = float(mi["bolt_spacing_mm"]) / 2.0
    bolt_r = float(mi["bolt_hole_diameter_mm"]) / 2.0

    bx_half = float(bm["hole_spacing_x_mm"]) / 2.0
    by_half = float(bm["hole_spacing_y_mm"]) / 2.0
    by_c = float(bm["hole_center_y_mm"])
    m4_r = float(bm["hole_diameter_mm"]) / 2.0

    # 1. Vertical faceplate: X in [-W/2, W/2], Y in [0, t], Z in [0, H]
    faceplate = bd.Pos(0.0, t / 2.0, H / 2.0) * bd.Box(W, t, H)

    # 2. Horizontal base flange: X in [-W/2, W/2], Y in [0, D], Z in [0, t]
    base = bd.Pos(0.0, D / 2.0, t / 2.0) * bd.Box(W, D, t)

    part = faceplate + base

    # 3. Dual side stiffening gussets flush with outer X faces, clear of 42.3 mm motor body
    if gt > 0.0 and gl > 0.0:
        # Build triangular prism in YZ plane (normal along +X), extrude along X
        tri_pts = [(t, t), (t + gl, t), (t, t + gl)]
        with bd.BuildPart() as gusset_bp:
            with bd.BuildSketch(bd.Plane.YZ):
                with bd.BuildLine():
                    bd.Polyline(*tri_pts, close=True)
                bd.make_face()
            bd.extrude(amount=gt)
        gusset_template = gusset_bp.part
        left_gusset = bd.Pos(-W / 2.0, 0.0, 0.0) * gusset_template
        right_gusset = bd.Pos(W / 2.0 - gt, 0.0, 0.0) * gusset_template
        part = part + left_gusset + right_gusset

    # 4. Subtract NEMA-17 center pilot bore (axis along Y)
    bore_cutter = (
        bd.Pos(0.0, t / 2.0, zc)
        * bd.Rot(90, 0, 0)
        * bd.Cylinder(radius=pilot_r, height=t + 2.0)
    )
    part = part - bore_cutter

    # 5. Subtract 4x M3 mounting clearance holes on exact 31.0 x 31.0 mm square
    for sx in (-1.0, 1.0):
        for sz in (-1.0, 1.0):
            hole_cutter = (
                bd.Pos(sx * bolt_half, t / 2.0, zc + sz * bolt_half)
                * bd.Rot(90, 0, 0)
                * bd.Cylinder(radius=bolt_r, height=t + 2.0)
            )
            part = part - hole_cutter

    # 6. Subtract 4x M4 base mounting holes (axis along Z)
    for sx in (-1.0, 1.0):
        for sy in (-1.0, 1.0):
            base_cutter = bd.Pos(sx * bx_half, by_c + sy * by_half, t / 2.0) * bd.Cylinder(
                radius=m4_r, height=t + 2.0
            )
            part = part - base_cutter

    # 7. Optional subtle corner fillets on top-left/top-right faceplate corners and front-left/right base corners
    if fillet_r > 0.0:
        corner_edges = []
        for e in part.edges():
            c = e.center()
            # Top vertical faceplate corners: edges parallel to Y at |X|≈W/2, Z≈H
            if (
                abs(abs(c.X) - W / 2.0) < 0.01
                and abs(c.Z - H) < 0.01
                and abs(c.Y - t / 2.0) < 0.01
            ) or (
                abs(abs(c.X) - W / 2.0) < 0.01
                and abs(c.Y - D) < 0.01
                and abs(c.Z - t / 2.0) < 0.01
            ):
                corner_edges.append(e)
        if corner_edges:
            part = bd.fillet(corner_edges, radius=fillet_r)

    return part.solid()


def _write_urdf(solid: bd.Solid, spec: dict[str, Any], stl_filename: str, urdf_path: Path) -> None:
    """Emit a physics-accurate URDF with SI units (m, kg, kg*m^2) derived directly from OCCT B-Rep."""
    density_kg_mm3 = float(spec["material"]["density_g_cm3"]) * 1e-6
    volume_mm3 = float(solid.volume)
    mass_kg = volume_mm3 * density_kg_mm3
    com_mm = solid.center(bd.CenterOf.MASS)
    com_m = (float(com_mm.X) * 1e-3, float(com_mm.Y) * 1e-3, float(com_mm.Z) * 1e-3)

    # OCCT matrix_of_inertia is unit-density in mm^5 -> kg*m^2 = I_mm5 * density_kg_mm3 * 1e-6
    I_kg_m2 = np.asarray(solid.matrix_of_inertia, dtype=np.float64) * density_kg_mm3 * 1e-6
    ixx, ixy, ixz = float(I_kg_m2[0, 0]), float(I_kg_m2[0, 1]), float(I_kg_m2[0, 2])
    iyy, iyz, izz = float(I_kg_m2[1, 1]), float(I_kg_m2[1, 2]), float(I_kg_m2[2, 2])

    urdf_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<robot name="{spec['part_name']}">
  <mujoco>
    <compiler meshdir="." discardvisual="false" balanceinertia="false" fusestatic="false"/>
  </mujoco>
  <link name="world"/>
  <joint name="world_to_bracket" type="fixed">
    <parent link="world"/>
    <child link="bracket_link"/>
    <origin xyz="0 0 0" rpy="0 0 0"/>
  </joint>
  <link name="bracket_link">
    <inertial>
      <origin xyz="{com_m[0]:.8f} {com_m[1]:.8f} {com_m[2]:.8f}" rpy="0 0 0"/>
      <mass value="{mass_kg:.8f}"/>
      <inertia ixx="{ixx:.10e}" ixy="{ixy:.10e}" ixz="{ixz:.10e}" iyy="{iyy:.10e}" iyz="{iyz:.10e}" izz="{izz:.10e}"/>
    </inertial>
    <visual>
      <origin xyz="0 0 0" rpy="0 0 0"/>
      <geometry>
        <mesh filename="{stl_filename}" scale="0.001 0.001 0.001"/>
      </geometry>
    </visual>
    <collision>
      <origin xyz="0 0 0" rpy="0 0 0"/>
      <geometry>
        <mesh filename="{stl_filename}" scale="0.001 0.001 0.001"/>
      </geometry>
    </collision>
  </link>
</robot>
"""
    urdf_path.write_text(urdf_xml, encoding="utf-8")


def generate_nema17_bracket(spec_path: str | Path, output_dir: str | Path) -> dict[str, Path]:
    """Generate STEP, STL, and URDF outputs from spec.json."""
    spec = load_and_validate_spec(spec_path, "robotics_spec.schema.json")
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    solid = build_nema17_bracket_solid(spec)

    step_path = out_dir / spec["exports"]["step_filename"]
    stl_path = out_dir / spec["exports"]["stl_filename"]
    urdf_path = out_dir / spec["exports"]["urdf_filename"]

    bd.export_step(solid, str(step_path), unit=bd.Unit.MM, timestamp="2026-01-01T00:00:00")
    bd.export_stl(solid, str(stl_path), tolerance=0.005, angular_tolerance=0.05)
    _write_urdf(solid, spec, spec["exports"]["stl_filename"], urdf_path)

    return {"step": step_path, "stl": stl_path, "urdf": urdf_path}


def main() -> int:
    poc_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Generate PoC 2 NEMA-17 mounting bracket.")
    parser.add_argument("--spec", default=str(poc_dir / "spec.json"))
    parser.add_argument("--out-dir", default=str(poc_dir / "outputs"))
    args = parser.parse_args()
    paths = generate_nema17_bracket(args.spec, args.out_dir)
    for k, v in paths.items():
        print(f"Generated {k.upper()}: {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
