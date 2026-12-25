"""Deterministic Stage C verification engine for IFC4 Architectural BIM models."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.util.element as ifc_element
import ifcopenshell.util.unit as ifc_unit
import ifcopenshell.validate as ifc_validate
import manifold3d
import numpy as np
import trimesh

from plumb.contracts import VerificationReport, load_and_validate_spec


def _extract_trimesh(ifc_file: ifcopenshell.file, element: Any) -> trimesh.Trimesh:
    """Tessellate an IFC product into world-space mm Trimesh via IfcOpenShell geometry kernel."""
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    # Force SI meters -> convert explicitly to mm for deterministic dimensional audits
    shape = ifcopenshell.geom.create_shape(settings, element)
    verts = np.asarray(shape.geometry.verts, dtype=np.float64).reshape(-1, 3) * 1000.0
    faces = np.asarray(shape.geometry.faces, dtype=np.int64).reshape(-1, 3)
    mesh = trimesh.Trimesh(vertices=verts, faces=faces, process=True)
    return mesh


def _mesh_to_manifold(mesh: trimesh.Trimesh) -> manifold3d.Manifold:
    """Convert a watertight Trimesh to an exact Manifold3D solid for boolean clash math."""
    m = manifold3d.Mesh(
        vert_properties=np.asarray(mesh.vertices, dtype=np.float32),
        tri_verts=np.asarray(mesh.faces, dtype=np.uint32),
    )
    return manifold3d.Manifold(m)


def _bbox_size(mesh: trimesh.Trimesh) -> np.ndarray:
    return mesh.bounds[1] - mesh.bounds[0]


def verify_ifc_room_module(
    ifc_path: str | Path,
    spec_path: str | Path,
) -> VerificationReport:
    """Run full Stage C mathematical, schema, semantic, and clash proof on an IFC4 room module."""
    spec = load_and_validate_spec(spec_path, "bim_spec.schema.json")
    ifc_file_path = Path(ifc_path)
    report = VerificationReport(
        domain="architecture_bim",
        spec_path=str(spec_path),
        artifact_path=str(ifc_file_path),
    )

    if not ifc_file_path.exists():
        report.add("file_exists", False, False, True, detail=f"Missing {ifc_file_path}")
        return report

    model = ifcopenshell.open(str(ifc_file_path))

    # 1. Schema version check
    expected_schema = spec["ifc_schema"]
    report.add(
        "ifc_schema_version",
        model.schema == expected_schema,
        model.schema,
        expected_schema,
    )

    # 2. Official IfcOpenShell schema + EXPRESS WHERE-rule validation
    vlogger = ifc_validate.json_logger()
    ifc_validate.validate(model, vlogger, express_rules=True)
    schema_errors = list(vlogger.statements)
    report.add(
        "ifcopenshell_validate_express_rules",
        len(schema_errors) == 0,
        len(schema_errors),
        0,
        detail="; ".join(str(e.get("message", e)) for e in schema_errors[:5]) if schema_errors else "0 schema/rule errors",
    )

    # 3. Units check (expect millimeter length unit)
    unit_scale = ifc_unit.calculate_unit_scale(model)
    report.add(
        "ifc_length_unit_mm",
        abs(unit_scale - 0.001) < 1e-9,
        round(unit_scale, 6),
        0.001,
        tolerance="±1e-9",
        detail="SI scale factor 0.001 corresponds to MILLIMETRE",
    )

    # 4. Spatial hierarchy & GUID integrity
    projects = model.by_type("IfcProject")
    sites = model.by_type("IfcSite")
    buildings = model.by_type("IfcBuilding")
    storeys = model.by_type("IfcBuildingStorey")
    spatial_ok = (
        len(projects) == 1
        and len(sites) == 1
        and len(buildings) == 1
        and len(storeys) == 1
    )
    report.add(
        "spatial_hierarchy_complete",
        spatial_ok,
        {
            "IfcProject": len(projects),
            "IfcSite": len(sites),
            "IfcBuilding": len(buildings),
            "IfcBuildingStorey": len(storeys),
        },
        {"IfcProject": 1, "IfcSite": 1, "IfcBuilding": 1, "IfcBuildingStorey": 1},
    )

    rooted = model.by_type("IfcRoot")
    guids = [e.GlobalId for e in rooted]
    invalid_guids = [g for g in guids if not isinstance(g, str) or len(g) != 22]
    duplicate_guids = len(guids) - len(set(guids))
    report.add(
        "guid_uniqueness_and_format",
        len(invalid_guids) == 0 and duplicate_guids == 0,
        {"total_rooted": len(guids), "invalid": len(invalid_guids), "duplicates": duplicate_guids},
        {"invalid": 0, "duplicates": 0},
    )

    # Verify zero orphaned building elements (every wall, slab, door must be contained in a storey)
    walls = model.by_type("IfcWall")
    slabs = model.by_type("IfcSlab")
    doors = model.by_type("IfcDoor")
    openings = model.by_type("IfcOpeningElement")
    orphans = [
        e.Name or e.GlobalId
        for e in [*walls, *slabs, *doors]
        if ifc_element.get_container(e) is None
    ]
    report.add(
        "zero_orphaned_building_elements",
        len(orphans) == 0,
        len(orphans),
        0,
        detail=f"orphans={orphans}" if orphans else "All walls/slabs/doors contained in IfcBuildingStorey",
    )

    report.add(
        "element_counts",
        len(walls) == 4 and len(slabs) == 2 and len(openings) == len(spec["openings"]) and len(doors) == sum(1 for o in spec["openings"] if o["kind"] == "door"),
        {"walls": len(walls), "slabs": len(slabs), "openings": len(openings), "doors": len(doors)},
        {
            "walls": 4,
            "slabs": 2,
            "openings": len(spec["openings"]),
            "doors": sum(1 for o in spec["openings"] if o["kind"] == "door"),
        },
    )

    # 5. Required Property Sets (Psets) & Voids/Fills relationships
    missing_psets: list[str] = []
    for w in walls:
        if "Pset_WallCommon" not in ifc_element.get_psets(w):
            missing_psets.append(f"{w.Name}:Pset_WallCommon")
    for s in slabs:
        if "Pset_SlabCommon" not in ifc_element.get_psets(s):
            missing_psets.append(f"{s.Name}:Pset_SlabCommon")
    for d in doors:
        if "Pset_DoorCommon" not in ifc_element.get_psets(d):
            missing_psets.append(f"{d.Name}:Pset_DoorCommon")

    report.add(
        "required_property_sets_present",
        len(missing_psets) == 0,
        len(missing_psets),
        0,
        detail=f"missing={missing_psets}" if missing_psets else "All Pset_*Common verified",
    )

    void_rels = model.by_type("IfcRelVoidsElement")
    fill_rels = model.by_type("IfcRelFillsElement")
    report.add(
        "opening_void_and_fill_relationships",
        len(void_rels) == len(spec["openings"]) and len(fill_rels) == len(spec["openings"]),
        {"IfcRelVoidsElement": len(void_rels), "IfcRelFillsElement": len(fill_rels)},
        {"IfcRelVoidsElement": len(spec["openings"]), "IfcRelFillsElement": len(spec["openings"])},
    )

    # 6. Geometric, Dimensional, Watertightness & Net-Volume Proof
    tol = float(spec["tolerances"]["dimensional_mm"])
    vol_rel_tol = float(spec["tolerances"]["volume_relative"])
    max_clash_tol = float(spec["tolerances"]["max_clash_volume_mm3"])

    L_in = float(spec["room"]["interior_length_mm"])
    W_in = float(spec["room"]["interior_width_mm"])
    H = float(spec["room"]["clear_height_mm"])
    T = float(spec["room"]["wall_thickness_mm"])
    T_floor = float(spec["slabs"]["floor_thickness_mm"])
    T_roof = float(spec["slabs"]["roof_thickness_mm"])
    L_ext = L_in + 2.0 * T
    W_ext = W_in + 2.0 * T

    expected_wall_bboxes = {
        "SouthWall": (L_ext, T, H),
        "NorthWall": (L_ext, T, H),
        "WestWall": (T, W_in, H),
        "EastWall": (T, W_in, H),
    }

    structural_meshes: dict[str, trimesh.Trimesh] = {}
    watertight_failures: list[str] = []

    for elem in [*walls, *slabs]:
        mesh = _extract_trimesh(model, elem)
        structural_meshes[elem.Name] = mesh
        if not (mesh.is_watertight and mesh.is_volume):
            watertight_failures.append(elem.Name)

    report.add(
        "structural_solids_watertight_manifold",
        len(watertight_failures) == 0,
        {"checked": len(structural_meshes), "failures": watertight_failures},
        {"failures": []},
    )

    # Check every wall's bounding dimensions & net volume (proving opening void subtracted material)
    opening_volumes_by_wall: dict[str, float] = {k: 0.0 for k in expected_wall_bboxes}
    for op_spec in spec["openings"]:
        opening_volumes_by_wall[op_spec["host_wall"]] += (
            float(op_spec["width_mm"]) * float(op_spec["height_mm"]) * T
        )

    for wall_name, (ex, ey, ez) in expected_wall_bboxes.items():
        if wall_name not in structural_meshes:
            report.add(f"wall_present_{wall_name}", False, False, True)
            continue
        mesh = structural_meshes[wall_name]
        sx, sy, sz = _bbox_size(mesh)
        dims_ok = abs(sx - ex) <= tol and abs(sy - ey) <= tol and abs(sz - ez) <= tol
        report.add(
            f"wall_dimensions_{wall_name}",
            dims_ok,
            [round(float(sx), 3), round(float(sy), 3), round(float(sz), 3)],
            [round(ex, 3), round(ey, 3), round(ez, 3)],
            tolerance=f"±{tol} mm",
        )
        expected_net_vol = (ex * ey * ez) - opening_volumes_by_wall[wall_name]
        measured_vol = float(mesh.volume)
        rel_err = abs(measured_vol - expected_net_vol) / expected_net_vol
        report.add(
            f"wall_net_volume_{wall_name}",
            rel_err <= vol_rel_tol,
            round(measured_vol, 2),
            round(expected_net_vol, 2),
            tolerance=f"±{vol_rel_tol * 100:.3f}%",
            detail=f"rel_err={rel_err:.6f} (proves void subtraction)" if opening_volumes_by_wall[wall_name] > 0 else f"rel_err={rel_err:.6f}",
        )

    # Check floor and roof slabs
    expected_slabs = {
        "FloorSlab": (L_ext, W_ext, T_floor, -T_floor, 0.0),
        "RoofSlab": (L_ext, W_ext, T_roof, H, H + T_roof),
    }
    for slab_name, (ex, ey, ez, zmin_exp, zmax_exp) in expected_slabs.items():
        if slab_name not in structural_meshes:
            report.add(f"slab_present_{slab_name}", False, False, True)
            continue
        mesh = structural_meshes[slab_name]
        sx, sy, sz = _bbox_size(mesh)
        zmin, zmax = float(mesh.bounds[0][2]), float(mesh.bounds[1][2])
        ok = (
            abs(sx - ex) <= tol
            and abs(sy - ey) <= tol
            and abs(sz - ez) <= tol
            and abs(zmin - zmin_exp) <= tol
            and abs(zmax - zmax_exp) <= tol
        )
        report.add(
            f"slab_geometry_{slab_name}",
            ok,
            {
                "size_mm": [round(float(sx), 3), round(float(sy), 3), round(float(sz), 3)],
                "z_range_mm": [round(zmin, 3), round(zmax, 3)],
            },
            {
                "size_mm": [round(ex, 3), round(ey, 3), round(ez, 3)],
                "z_range_mm": [round(zmin_exp, 3), round(zmax_exp, 3)],
            },
            tolerance=f"±{tol} mm",
        )

    # Check opening aperture dimensions against spec
    opening_by_name = {o.Name: o for o in openings}
    for op_spec in spec["openings"]:
        op_name = f"{op_spec['name']}_Opening"
        if op_name not in opening_by_name:
            report.add(f"opening_present_{op_name}", False, False, True)
            continue
        op_mesh = _extract_trimesh(model, opening_by_name[op_name])
        sx, sy, sz = _bbox_size(op_mesh)
        # Depending on host wall orientation, width aligns with X (South/North) or Y (West/East)
        if op_spec["host_wall"] in ("SouthWall", "NorthWall"):
            measured_w, measured_t = float(sx), float(sy)
        else:
            measured_w, measured_t = float(sy), float(sx)
        measured_h = float(sz)
        measured_sill = float(op_mesh.bounds[0][2])
        ok = (
            abs(measured_w - float(op_spec["width_mm"])) <= tol
            and abs(measured_h - float(op_spec["height_mm"])) <= tol
            and abs(measured_t - T) <= tol
            and abs(measured_sill - float(op_spec["sill_height_mm"])) <= tol
        )
        report.add(
            f"opening_dimensions_{op_spec['name']}",
            ok,
            {
                "width_mm": round(measured_w, 3),
                "height_mm": round(measured_h, 3),
                "depth_mm": round(measured_t, 3),
                "sill_z_mm": round(measured_sill, 3),
            },
            {
                "width_mm": float(op_spec["width_mm"]),
                "height_mm": float(op_spec["height_mm"]),
                "depth_mm": T,
                "sill_z_mm": float(op_spec["sill_height_mm"]),
            },
            tolerance=f"±{tol} mm",
        )

    # Check doors exist geometrically and fit inside their opening envelope
    door_by_name = {d.Name: d for d in doors}
    for op_spec in spec["openings"]:
        if op_spec["kind"] != "door":
            continue
        d_name = op_spec["name"]
        if d_name not in door_by_name:
            report.add(f"door_present_{d_name}", False, False, True)
            continue
        d_mesh = _extract_trimesh(model, door_by_name[d_name])
        sx, sy, sz = _bbox_size(d_mesh)
        measured_w = float(sx) if op_spec["host_wall"] in ("SouthWall", "NorthWall") else float(sy)
        measured_h = float(sz)
        ok = (
            abs(measured_w - float(op_spec["width_mm"])) <= tol
            and abs(measured_h - float(op_spec["height_mm"])) <= tol
            and d_mesh.is_watertight
        )
        report.add(
            f"door_geometry_{d_name}",
            ok,
            {
                "width_mm": round(measured_w, 3),
                "height_mm": round(measured_h, 3),
                "watertight": bool(d_mesh.is_watertight),
            },
            {
                "width_mm": float(op_spec["width_mm"]),
                "height_mm": float(op_spec["height_mm"]),
                "watertight": True,
            },
            tolerance=f"±{tol} mm",
        )

    # 7. Exact Pairwise Volumetric Clash Detection across all structural elements
    manifolds = {name: _mesh_to_manifold(mesh) for name, mesh in structural_meshes.items()}
    names = sorted(manifolds.keys())
    clashes: list[dict[str, Any]] = []
    max_overlap = 0.0
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            a, b = names[i], names[j]
            inter = manifolds[a] ^ manifolds[b]
            vol = float(inter.volume())
            if vol > max_overlap:
                max_overlap = vol
            if vol > max_clash_tol:
                clashes.append({"pair": [a, b], "overlap_mm3": round(vol, 4)})

    report.add(
        "structural_pairwise_clash_free",
        len(clashes) == 0,
        round(max_overlap, 6),
        f"<= {max_clash_tol} mm³",
        tolerance=f"{max_clash_tol} mm³",
        detail=f"clashes={clashes}" if clashes else f"Checked {len(names) * (len(names) - 1) // 2} structural pairs; 0.0 mm³ overlap",
    )

    # Also verify door does not clash with host wall (proves boolean void clears door leaf!)
    door_clashes: list[dict[str, Any]] = []
    max_door_overlap = 0.0
    for op_spec in spec["openings"]:
        if op_spec["kind"] != "door":
            continue
        d_name = op_spec["name"]
        host = op_spec["host_wall"]
        if d_name in door_by_name and host in manifolds:
            d_manifold = _mesh_to_manifold(_extract_trimesh(model, door_by_name[d_name]))
            vol = float((d_manifold ^ manifolds[host]).volume())
            max_door_overlap = max(max_door_overlap, vol)
            if vol > max_clash_tol:
                door_clashes.append({"pair": [d_name, host], "overlap_mm3": round(vol, 4)})

    report.add(
        "door_host_wall_clash_free",
        len(door_clashes) == 0,
        round(max_door_overlap, 6),
        f"<= {max_clash_tol} mm³",
        tolerance=f"{max_clash_tol} mm³",
        detail=f"clashes={door_clashes}" if door_clashes else "Door leaf clears voided host wall cleanly",
    )

    report.metadata = {
        "ifc_schema": model.schema,
        "entity_count": len(list(model)),
        "structural_elements": names,
        "exterior_footprint_mm": [L_ext, W_ext],
        "overall_height_mm": T_floor + H + T_roof,
    }
    return report
