"""Deterministic Stage C verification engine for B-Rep STEP + URDF Robotics/Mechanical parts."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import build123d as bd
import mujoco
import numpy as np
import trimesh

from plumb.contracts import VerificationReport, load_and_validate_spec


def build_reference_nema17_motor(spec: dict[str, Any]) -> bd.Solid:
    """Build a standard NEMA-17 reference envelope solid seated against the bracket faceplate.

    Coordinate convention (matches bracket):
    - X: centered at 0 ([-W/2, +W/2])
    - Y: vertical faceplate lies in Y in [0, thickness]; motor body sits on Y >= thickness
      (towards +Y, resting over the base flange, with pilot boss protruding into Y in [thickness - pilot_h, thickness]
      and shaft protruding through Y < thickness towards -Y).
    - Z: base bottom lies on Z = 0; motor shaft axis is at Z = center_height_mm.
    """
    g = spec["geometry"]
    mi = spec["motor_interface"]
    m = spec["mating_reference_motor"]

    t = float(g["thickness_mm"])
    zc = float(mi["center_height_mm"])

    bw = float(m["body_width_mm"])
    bh = float(m["body_height_mm"])
    bl = float(m["body_length_mm"])
    pilot_r = float(m["pilot_diameter_mm"]) / 2.0
    pilot_h = float(m["pilot_height_mm"])
    shaft_r = float(m["shaft_diameter_mm"]) / 2.0
    shaft_l = float(m["shaft_length_mm"])

    # Motor body sits flush on Y = t, extending to Y = t + bl
    body = bd.Pos(0.0, t + bl / 2.0, zc) * bd.Box(bw, bl, bh)
    # Pilot boss extends from Y = t into the bore towards -Y: Y in [t - pilot_h, t]
    pilot = (
        bd.Pos(0.0, t - pilot_h / 2.0, zc)
        * bd.Rot(90, 0, 0)
        * bd.Cylinder(radius=pilot_r, height=pilot_h)
    )
    # Output shaft extends from Y = t - pilot_h towards -Y: length shaft_l
    shaft = (
        bd.Pos(0.0, t - pilot_h - shaft_l / 2.0, zc)
        * bd.Rot(90, 0, 0)
        * bd.Cylinder(radius=shaft_r, height=shaft_l)
    )
    motor = body + pilot + shaft
    return motor.solid()


def _deduplicate_cylinders(
    faces: list[bd.Face],
    target_axis: tuple[float, float, float],
    angle_tol_deg: float = 1.0,
    holes_only: bool = True,
) -> list[dict[str, Any]]:
    """Extract unique cylindrical features whose rotation axis aligns with target_axis.

    When holes_only=True, uses the face outward normal at the face midpoint:
    if dot(normal, vector_to_axis) > 0, the surface is concave (an internal bore/hole);
    if < 0, it is convex (an exterior boss or corner fillet) and excluded.
    """
    t_vec = np.asarray(target_axis, dtype=np.float64)
    t_vec /= np.linalg.norm(t_vec)
    cos_thresh = math.cos(math.radians(angle_tol_deg))

    clusters: list[dict[str, Any]] = []
    for face in faces:
        if face.geom_type != bd.GeomType.CYLINDER:
            continue
        axis = face.axis_of_rotation
        d = np.asarray([axis.direction.X, axis.direction.Y, axis.direction.Z], dtype=np.float64)
        d /= np.linalg.norm(d)
        if abs(float(np.dot(d, t_vec))) < cos_thresh:
            continue

        # Project axis position onto plane perpendicular to target_axis to identify axis line
        p_axis = np.asarray([axis.position.X, axis.position.Y, axis.position.Z], dtype=np.float64)
        p_perp = p_axis - np.dot(p_axis, t_vec) * t_vec

        if holes_only:
            # Sample surface midpoint & outward solid normal to distinguish concave holes from convex fillets
            f_pt = face.position_at(0.5, 0.5)
            f_n = face.normal_at(f_pt)
            pt_vec = np.asarray([f_pt.X, f_pt.Y, f_pt.Z], dtype=np.float64)
            n_vec = np.asarray([f_n.X, f_n.Y, f_n.Z], dtype=np.float64)
            pt_perp = pt_vec - np.dot(pt_vec, t_vec) * t_vec
            to_axis = p_perp - pt_perp
            if float(np.dot(n_vec, to_axis)) <= 0.0:
                continue

        diameter = float(face.radius) * 2.0

        # Check if an existing cluster has the same axis line and diameter (split seam faces)
        matched = False
        for c in clusters:
            if (
                np.linalg.norm(c["axis_perp"] - p_perp) < 0.05
                and abs(c["diameter"] - diameter) < 0.05
            ):
                c["faces"].append(face)
                matched = True
                break
        if not matched:
            clusters.append(
                {
                    "axis_perp": p_perp,
                    "diameter": diameter,
                    "faces": [face],
                }
            )
    return clusters


def verify_robotics_bracket(
    step_path: str | Path,
    spec_path: str | Path,
    stl_path: str | Path | None = None,
    urdf_path: str | Path | None = None,
) -> VerificationReport:
    """Run full Stage C mathematical B-Rep, tolerance, clash, inertia, and MuJoCo URDF verification."""
    spec = load_and_validate_spec(spec_path, "robotics_spec.schema.json")
    step_file = Path(step_path)
    report = VerificationReport(
        domain="robotics_mechanical",
        spec_path=str(spec_path),
        artifact_path=str(step_file),
    )

    if not step_file.exists():
        report.add("step_file_exists", False, False, True, detail=f"Missing {step_file}")
        return report

    tol = float(spec["tolerances"]["dimensional_mm"])
    conc_tol = float(spec["tolerances"]["concentricity_mm"])
    vol_rel_tol = float(spec["tolerances"]["volume_relative"])
    max_clash_tol = float(spec["tolerances"]["max_clash_volume_mm3"])

    # 1. Re-import STEP from disk (never trust in-memory construction objects alone)
    imported = bd.import_step(str(step_file))
    solids = imported.solids()
    report.add(
        "step_single_solid",
        len(solids) == 1,
        len(solids),
        1,
    )
    if not solids:
        return report
    solid = solids[0]

    # 2. B-Rep topological validity & manifoldness (OCCT BRepCheck_Analyzer + shell closure)
    shells = solid.shells()
    is_valid = bool(solid.is_valid)
    is_manifold = bool(solid.is_manifold)
    volume_mm3 = float(solid.volume)
    report.add(
        "brep_valid_and_manifold",
        is_valid and is_manifold and len(shells) == 1 and volume_mm3 > 0.0,
        {
            "is_valid": is_valid,
            "is_manifold": is_manifold,
            "shells": len(shells),
            "volume_mm3": round(volume_mm3, 4),
        },
        {"is_valid": True, "is_manifold": True, "shells": 1, "volume_mm3": "> 0"},
    )

    # 3. Overall Bounding Box Audit
    g = spec["geometry"]
    bbox = solid.bounding_box()
    sx = float(bbox.size.X)
    sy = float(bbox.size.Y)
    sz = float(bbox.size.Z)
    ex = float(g["width_mm"])
    ey = float(g["base_depth_mm"])
    ez = float(g["faceplate_height_mm"])
    bbox_ok = abs(sx - ex) <= tol and abs(sy - ey) <= tol and abs(sz - ez) <= tol
    report.add(
        "bounding_box_dimensions",
        bbox_ok,
        [round(sx, 4), round(sy, 4), round(sz, 4)],
        [ex, ey, ez],
        tolerance=f"±{tol} mm",
    )

    # 4. Plate thickness check via planar face pairs perpendicular to Y (faceplate) and Z (base)
    t_exp = float(g["thickness_mm"])
    y_plane_positions = sorted(
        {
            round(float(f.center().Y), 4)
            for f in solid.faces()
            if f.geom_type == bd.GeomType.PLANE
            and abs(abs(float(f.normal_at().Y)) - 1.0) < 1e-4
        }
    )
    z_plane_positions = sorted(
        {
            round(float(f.center().Z), 4)
            for f in solid.faces()
            if f.geom_type == bd.GeomType.PLANE
            and abs(abs(float(f.normal_at().Z)) - 1.0) < 1e-4
        }
    )
    faceplate_thick = (
        abs((y_plane_positions[1] - y_plane_positions[0]) - t_exp) <= tol
        if len(y_plane_positions) >= 2
        else False
    )
    base_thick = (
        abs((z_plane_positions[1] - z_plane_positions[0]) - t_exp) <= tol
        if len(z_plane_positions) >= 2
        else False
    )
    report.add(
        "plate_thickness_faceplate_and_base",
        faceplate_thick and base_thick,
        {
            "faceplate_y_planes_mm": y_plane_positions[:2],
            "base_z_planes_mm": z_plane_positions[:2],
        },
        {"thickness_mm": t_exp},
        tolerance=f"±{tol} mm",
    )

    # 5. Motor Interface Audit: Pilot Bore + 4× M3 Bolt Pattern + Concentricity (axis along Y)
    mi = spec["motor_interface"]
    y_cyls = _deduplicate_cylinders(list(solid.faces()), target_axis=(0.0, 1.0, 0.0))

    pilot_exp = float(mi["pilot_bore_diameter_mm"])
    bolt_d_exp = float(mi["bolt_hole_diameter_mm"])
    bolt_s_exp = float(mi["bolt_spacing_mm"])
    zc_exp = float(mi["center_height_mm"])

    # Identify pilot bore (largest cylinder near pilot_exp) and 4 M3 holes (near bolt_d_exp)
    pilot_candidates = [c for c in y_cyls if abs(c["diameter"] - pilot_exp) < 2.0]
    m3_candidates = [c for c in y_cyls if abs(c["diameter"] - bolt_d_exp) < 1.0]

    report.add(
        "nema17_pilot_bore_found",
        len(pilot_candidates) == 1,
        len(pilot_candidates),
        1,
    )
    report.add(
        "nema17_m3_mounting_holes_count",
        len(m3_candidates) == 4,
        len(m3_candidates),
        4,
    )

    if len(pilot_candidates) == 1 and len(m3_candidates) == 4:
        pilot = pilot_candidates[0]
        pilot_d = pilot["diameter"]
        pilot_xz = np.array([pilot["axis_perp"][0], pilot["axis_perp"][2]], dtype=np.float64)

        report.add(
            "nema17_pilot_bore_diameter",
            abs(pilot_d - pilot_exp) <= tol,
            round(pilot_d, 4),
            pilot_exp,
            tolerance=f"±{tol} mm",
        )
        report.add(
            "nema17_pilot_bore_center_position",
            abs(pilot_xz[0] - 0.0) <= tol and abs(pilot_xz[1] - zc_exp) <= tol,
            [round(float(pilot_xz[0]), 4), round(float(pilot_xz[1]), 4)],
            [0.0, zc_exp],
            tolerance=f"±{tol} mm",
        )

        # M3 hole diameters
        m3_diams = [round(c["diameter"], 4) for c in m3_candidates]
        diams_ok = all(abs(d - bolt_d_exp) <= tol for d in m3_diams)
        report.add(
            "nema17_m3_hole_diameters",
            diams_ok,
            m3_diams,
            [bolt_d_exp] * 4,
            tolerance=f"±{tol} mm",
        )

        # Pairwise distances among the 4 M3 holes: 4 sides == 31.00 mm, 2 diagonals == 31*sqrt(2)
        pts = [np.array([c["axis_perp"][0], c["axis_perp"][2]], dtype=np.float64) for c in m3_candidates]
        dists = sorted(
            float(np.linalg.norm(pts[i] - pts[j]))
            for i in range(4)
            for j in range(i + 1, 4)
        )
        diag_exp = bolt_s_exp * math.sqrt(2.0)
        sides = dists[:4]
        diags = dists[4:]
        sides_ok = all(abs(d - bolt_s_exp) <= tol for d in sides)
        diags_ok = all(abs(d - diag_exp) <= tol for d in diags)
        report.add(
            "nema17_bolt_pattern_spacing",
            sides_ok and diags_ok,
            {
                "sides_mm": [round(d, 4) for d in sides],
                "diagonals_mm": [round(d, 4) for d in diags],
            },
            {
                "sides_mm": [round(bolt_s_exp, 4)] * 4,
                "diagonals_mm": [round(diag_exp, 4)] * 2,
            },
            tolerance=f"±{tol} mm",
        )

        # Concentricity: distance between pilot bore axis and centroid of 4 M3 bolt holes
        bolt_centroid = np.mean(pts, axis=0)
        concentricity_err = float(np.linalg.norm(pilot_xz - bolt_centroid))
        report.add(
            "nema17_pilot_to_bolt_concentricity",
            concentricity_err <= conc_tol,
            round(concentricity_err, 6),
            f"<= {conc_tol} mm",
            tolerance=f"±{conc_tol} mm",
        )

    # 6. Base Flange Mounting Holes Audit (axis along Z)
    bm = spec["base_mounting"]
    z_cyls = _deduplicate_cylinders(list(solid.faces()), target_axis=(0.0, 0.0, 1.0))
    m4_d_exp = float(bm["hole_diameter_mm"])
    m4_candidates = [c for c in z_cyls if abs(c["diameter"] - m4_d_exp) < 1.0]
    report.add(
        "base_m4_mounting_holes_count",
        len(m4_candidates) == 4,
        len(m4_candidates),
        4,
    )
    if len(m4_candidates) == 4:
        m4_diams = [round(c["diameter"], 4) for c in m4_candidates]
        m4_pts = [np.array([c["axis_perp"][0], c["axis_perp"][1]], dtype=np.float64) for c in m4_candidates]
        xs = sorted(p[0] for p in m4_pts)
        ys = sorted(p[1] for p in m4_pts)
        span_x = (xs[2] + xs[3]) / 2.0 - (xs[0] + xs[1]) / 2.0
        span_y = (ys[2] + ys[3]) / 2.0 - (ys[0] + ys[1]) / 2.0
        ok = (
            all(abs(d - m4_d_exp) <= tol for d in m4_diams)
            and abs(span_x - float(bm["hole_spacing_x_mm"])) <= tol
            and abs(span_y - float(bm["hole_spacing_y_mm"])) <= tol
        )
        report.add(
            "base_m4_hole_pattern_and_diameters",
            ok,
            {
                "diameters_mm": m4_diams,
                "spacing_x_mm": round(float(span_x), 4),
                "spacing_y_mm": round(float(span_y), 4),
            },
            {
                "diameters_mm": [m4_d_exp] * 4,
                "spacing_x_mm": float(bm["hole_spacing_x_mm"]),
                "spacing_y_mm": float(bm["hole_spacing_y_mm"]),
            },
            tolerance=f"±{tol} mm",
        )

    # 7. Mass, Center of Mass & Inertia Tensor Physical Validity (Positive-Definite + Triangle Inequality)
    density_g_cm3 = float(spec["material"]["density_g_cm3"])
    density_kg_mm3 = density_g_cm3 * 1e-6  # 1 g/cm^3 = 1e-6 kg/mm^3
    mass_kg = volume_mm3 * density_kg_mm3
    com_mm = solid.center(bd.CenterOf.MASS)
    # build123d matrix_of_inertia assumes unit density (1 / mm^3 -> mm^5). Scale by density_kg_mm3 * 1e-6 (mm^2->m^2)
    I_unit_mm5 = np.asarray(solid.matrix_of_inertia, dtype=np.float64)
    I_kg_m2 = I_unit_mm5 * density_kg_mm3 * 1e-6
    sym_err = float(np.max(np.abs(I_kg_m2 - I_kg_m2.T)))
    eigvals = np.sort(np.linalg.eigvalsh(I_kg_m2))
    triangle_ok = bool(eigvals[0] > 0 and (eigvals[0] + eigvals[1]) > eigvals[2])
    report.add(
        "inertia_tensor_physical_validity",
        sym_err < 1e-12 and triangle_ok,
        {
            "mass_kg": round(mass_kg, 6),
            "principal_inertia_kg_m2": [float(f"{v:.6e}") for v in eigvals],
            "symmetry_err": float(f"{sym_err:.3e}"),
        },
        {"eigenvalues": "> 0 & triangle inequality", "symmetry_err": "< 1e-12"},
    )

    # 8. Mating Reference NEMA-17 Motor Clash & Clearance Proof (OCCT Boolean Common)
    ref_motor = build_reference_nema17_motor(spec)
    clash_shape = solid.intersect(ref_motor)
    if clash_shape is None:
        clash_vol = 0.0
    elif hasattr(clash_shape, "solids"):
        clash_vol = float(sum(s.volume for s in clash_shape.solids()))
    else:
        clash_vol = float(clash_shape.volume)
    pilot_radial_clearance = (
        float(mi["pilot_bore_diameter_mm"]) - float(spec["mating_reference_motor"]["pilot_diameter_mm"])
    ) / 2.0
    report.add(
        "nema17_mating_motor_clash_free",
        clash_vol <= max_clash_tol and pilot_radial_clearance > 0.0,
        {
            "clash_volume_mm3": round(clash_vol, 6),
            "pilot_radial_clearance_mm": round(pilot_radial_clearance, 4),
        },
        {"clash_volume_mm3": f"<= {max_clash_tol}", "pilot_radial_clearance_mm": "> 0"},
        tolerance=f"{max_clash_tol} mm³",
    )

    # 9. Downstream STL Watertightness & Volume Consistency Check
    if stl_path is not None:
        stl_file = Path(stl_path)
        if not stl_file.exists():
            report.add("stl_export_exists", False, False, True)
        else:
            stl_mesh = trimesh.load_mesh(str(stl_file))
            stl_vol = float(stl_mesh.volume)
            rel_err = abs(stl_vol - volume_mm3) / volume_mm3
            report.add(
                "stl_watertight_and_volume_match",
                bool(stl_mesh.is_watertight and stl_mesh.is_volume and rel_err <= vol_rel_tol),
                {
                    "watertight": bool(stl_mesh.is_watertight),
                    "stl_volume_mm3": round(stl_vol, 4),
                    "brep_volume_mm3": round(volume_mm3, 4),
                    "rel_err": round(rel_err, 6),
                },
                {"watertight": True, "rel_err": f"<= {vol_rel_tol}"},
                tolerance=f"±{vol_rel_tol * 100:.2f}%",
            )

    # 10. Headless MuJoCo URDF Compilation & Physics Sanity Check
    if urdf_path is not None:
        urdf_file = Path(urdf_path)
        if not urdf_file.exists():
            report.add("urdf_export_exists", False, False, True)
        else:
            try:
                mj_model = mujoco.MjModel.from_xml_path(str(urdf_file))
                mj_data = mujoco.MjData(mj_model)
                mujoco.mj_forward(mj_model, mj_data)
                mj_masses = [float(m) for m in mj_model.body_mass[1:]]
                mj_inertias = [list(map(float, row)) for row in mj_model.body_inertia[1:]]
                total_mj_mass = sum(mj_masses)
                mass_rel_err = abs(total_mj_mass - mass_kg) / mass_kg if mass_kg > 0 else 1.0
                inertias_pos = all(all(v > 0.0 for v in row) for row in mj_inertias)
                finite_ok = bool(np.all(np.isfinite(mj_data.xpos)))
                report.add(
                    "mujoco_urdf_compile_and_physics",
                    len(mj_masses) >= 1 and mass_rel_err < 0.005 and inertias_pos and finite_ok,
                    {
                        "nbody": int(mj_model.nbody),
                        "mujoco_mass_kg": round(total_mj_mass, 6),
                        "brep_mass_kg": round(mass_kg, 6),
                        "mass_rel_err": round(mass_rel_err, 6),
                        "inertias_positive": inertias_pos,
                    },
                    {"mass_rel_err": "< 0.005", "inertias_positive": True, "finite_fk": True},
                )
            except Exception as exc:  # noqa: BLE001
                report.add(
                    "mujoco_urdf_compile_and_physics",
                    False,
                    f"Exception: {exc}",
                    "Clean MuJoCo compile + mj_forward",
                )

    report.metadata = {
        "part_name": spec["part_name"],
        "standard_reference": spec["standard_reference"],
        "material": spec["material"]["name"],
        "volume_mm3": round(volume_mm3, 4),
        "mass_kg": round(mass_kg, 6),
        "center_of_mass_mm": [round(float(com_mm.X), 4), round(float(com_mm.Y), 4), round(float(com_mm.Z), 4)],
    }
    return report
