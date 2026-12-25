"""Stage B parametric IFC4 room module generator driven strictly by Stage A spec.json."""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

import ifcopenshell
import ifcopenshell.api
import numpy as np

from plumb.contracts import load_and_validate_spec


def _make_extruded_box_rep(
    model: ifcopenshell.file,
    body_context: Any,
    length_x_mm: float,
    depth_y_mm: float,
    height_z_mm: float,
) -> Any:
    """Create a deterministic IfcExtrudedAreaSolid in local coordinates [0..L] x [0..D] x [0..H]."""
    pts = [
        model.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0)),
        model.create_entity("IfcCartesianPoint", Coordinates=(float(length_x_mm), 0.0)),
        model.create_entity("IfcCartesianPoint", Coordinates=(float(length_x_mm), float(depth_y_mm))),
        model.create_entity("IfcCartesianPoint", Coordinates=(0.0, float(depth_y_mm))),
        model.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0)),
    ]
    polyline = model.create_entity("IfcPolyline", Points=pts)
    profile = model.create_entity("IfcArbitraryClosedProfileDef", ProfileType="AREA", OuterCurve=polyline)
    origin = model.create_entity("IfcCartesianPoint", Coordinates=(0.0, 0.0, 0.0))
    axis_z = model.create_entity("IfcDirection", DirectionRatios=(0.0, 0.0, 1.0))
    axis_x = model.create_entity("IfcDirection", DirectionRatios=(1.0, 0.0, 0.0))
    pos = model.create_entity("IfcAxis2Placement3D", Location=origin, Axis=axis_z, RefDirection=axis_x)
    extrude_dir = model.create_entity("IfcDirection", DirectionRatios=(0.0, 0.0, 1.0))
    solid = model.create_entity(
        "IfcExtrudedAreaSolid",
        SweptArea=profile,
        Position=pos,
        ExtrudedDirection=extrude_dir,
        Depth=float(height_z_mm),
    )
    return model.create_entity(
        "IfcShapeRepresentation",
        ContextOfItems=body_context,
        RepresentationIdentifier="Body",
        RepresentationType="SweptSolid",
        Items=[solid],
    )


def _translation_matrix_mm(x_mm: float, y_mm: float, z_mm: float) -> np.ndarray:
    m = np.eye(4, dtype=np.float64)
    m[0, 3] = float(x_mm)
    m[1, 3] = float(y_mm)
    m[2, 3] = float(z_mm)
    return m


def _set_local_placement(model: ifcopenshell.file, product: Any, x_mm: float, y_mm: float, z_mm: float) -> None:
    ifcopenshell.api.run(
        "geometry.edit_object_placement",
        model,
        product=product,
        matrix=_translation_matrix_mm(x_mm, y_mm, z_mm),
        is_si=False,
    )


def generate_room_module(spec_path: str | Path, output_dir: str | Path) -> Path:
    """Generate a fully compliant, clash-free IFC4 room module from spec.json."""
    spec = load_and_validate_spec(spec_path, "bim_spec.schema.json")
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / spec["exports"]["ifc_filename"]

    model = ifcopenshell.api.run("project.create_file", version=spec["ifc_schema"])

    # Spatial hierarchy: Project -> Site -> Building -> BuildingStorey
    project = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcProject", name=spec["project_name"])
    ifcopenshell.api.run(
        "unit.assign_unit",
        model,
        length={"is_metric": True, "raw": "MILLIMETRES"},
        area={"is_metric": True, "raw": "SQUARE_METRES"},
        volume={"is_metric": True, "raw": "CUBIC_METRES"},
    )

    model_context = ifcopenshell.api.run("context.add_context", model, context_type="Model")
    body_context = ifcopenshell.api.run(
        "context.add_context",
        model,
        context_type="Model",
        context_identifier="Body",
        target_view="MODEL_VIEW",
        parent=model_context,
    )

    site = ifcopenshell.api.run("root.create_entity", model, ifc_class="IfcSite", name=spec.get("site_name", "Site"))
    building = ifcopenshell.api.run(
        "root.create_entity", model, ifc_class="IfcBuilding", name=spec.get("building_name", "Building")
    )
    storey = ifcopenshell.api.run(
        "root.create_entity", model, ifc_class="IfcBuildingStorey", name=spec.get("storey_name", "GroundFloor")
    )
    storey.Elevation = 0.0

    ifcopenshell.api.run("aggregate.assign_object", model, relating_object=project, products=[site])
    ifcopenshell.api.run("aggregate.assign_object", model, relating_object=site, products=[building])
    ifcopenshell.api.run("aggregate.assign_object", model, relating_object=building, products=[storey])

    _set_local_placement(model, site, 0.0, 0.0, 0.0)
    _set_local_placement(model, building, 0.0, 0.0, 0.0)
    _set_local_placement(model, storey, 0.0, 0.0, 0.0)

    # Materials
    wall_mat = ifcopenshell.api.run("material.add_material", model, name=spec["room"].get("wall_material", "Concrete"))
    slab_mat = ifcopenshell.api.run("material.add_material", model, name=spec["slabs"].get("slab_material", "Concrete"))

    # Parametric dimensions
    L_in = float(spec["room"]["interior_length_mm"])
    W_in = float(spec["room"]["interior_width_mm"])
    H = float(spec["room"]["clear_height_mm"])
    T = float(spec["room"]["wall_thickness_mm"])
    T_floor = float(spec["slabs"]["floor_thickness_mm"])
    T_roof = float(spec["slabs"]["roof_thickness_mm"])
    L_ext = L_in + 2.0 * T
    W_ext = W_in + 2.0 * T

    # Butt-jointed walls: zero overlap at corners!
    wall_defs = {
        "SouthWall": {"dims": (L_ext, T, H), "origin": (0.0, 0.0, 0.0)},
        "NorthWall": {"dims": (L_ext, T, H), "origin": (0.0, W_in + T, 0.0)},
        "WestWall": {"dims": (T, W_in, H), "origin": (0.0, T, 0.0)},
        "EastWall": {"dims": (T, W_in, H), "origin": (L_in + T, T, 0.0)},
    }

    wall_entities: dict[str, Any] = {}
    for w_name, cfg in wall_defs.items():
        wall = ifcopenshell.api.run(
            "root.create_entity", model, ifc_class="IfcWall", predefined_type="SOLIDWALL", name=w_name
        )
        ifcopenshell.api.run("spatial.assign_container", model, relating_structure=storey, products=[wall])
        _set_local_placement(model, wall, *cfg["origin"])
        rep = _make_extruded_box_rep(model, body_context, *cfg["dims"])
        ifcopenshell.api.run("geometry.assign_representation", model, product=wall, representation=rep)
        ifcopenshell.api.run("material.assign_material", model, products=[wall], material=wall_mat)

        pset = ifcopenshell.api.run("pset.add_pset", model, product=wall, name="Pset_WallCommon")
        ifcopenshell.api.run(
            "pset.edit_pset",
            model,
            pset=pset,
            properties={
                "Reference": f"EXT_WALL_{int(T)}MM",
                "IsExternal": bool(spec["room"].get("wall_is_external", True)),
                "LoadBearing": bool(spec["room"].get("wall_load_bearing", True)),
            },
        )
        wall_entities[w_name] = wall

    # Floor & Roof Slabs (exact flush contact with walls, 0.0 mm^3 overlap)
    slab_defs = [
        ("FloorSlab", "FLOOR", (L_ext, W_ext, T_floor), (0.0, 0.0, -T_floor)),
        ("RoofSlab", "ROOF", (L_ext, W_ext, T_roof), (0.0, 0.0, H)),
    ]
    for s_name, s_type, dims, origin in slab_defs:
        slab = ifcopenshell.api.run(
            "root.create_entity", model, ifc_class="IfcSlab", predefined_type=s_type, name=s_name
        )
        ifcopenshell.api.run("spatial.assign_container", model, relating_structure=storey, products=[slab])
        _set_local_placement(model, slab, *origin)
        rep = _make_extruded_box_rep(model, body_context, *dims)
        ifcopenshell.api.run("geometry.assign_representation", model, product=slab, representation=rep)
        ifcopenshell.api.run("material.assign_material", model, products=[slab], material=slab_mat)

        pset = ifcopenshell.api.run("pset.add_pset", model, product=slab, name="Pset_SlabCommon")
        ifcopenshell.api.run(
            "pset.edit_pset",
            model,
            pset=pset,
            properties={
                "Reference": f"SLAB_{s_type}_{int(dims[2])}MM",
                "IsExternal": s_type == "ROOF",
                "LoadBearing": True,
            },
        )

    # Openings & Doors (exact voiding + filling)
    for op_spec in spec["openings"]:
        host_name = op_spec["host_wall"]
        host_wall = wall_entities[host_name]
        w_origin = wall_defs[host_name]["origin"]
        op_w = float(op_spec["width_mm"])
        op_h = float(op_spec["height_mm"])
        op_sill = float(op_spec["sill_height_mm"])
        op_off = float(op_spec["offset_from_wall_start_mm"])
        panel_t = float(op_spec.get("panel_thickness_mm", 45.0))

        opening = ifcopenshell.api.run(
            "root.create_entity",
            model,
            ifc_class="IfcOpeningElement",
            predefined_type="OPENING",
            name=f"{op_spec['name']}_Opening",
        )
        if host_name in ("SouthWall", "NorthWall"):
            op_dims = (op_w, T, op_h)
            op_world = (w_origin[0] + op_off, w_origin[1], w_origin[2] + op_sill)
            door_dims = (op_w, panel_t, op_h)
            door_world = (op_world[0], op_world[1] + (T - panel_t) / 2.0, op_world[2])
        else:
            op_dims = (T, op_w, op_h)
            op_world = (w_origin[0], w_origin[1] + op_off, w_origin[2] + op_sill)
            door_dims = (panel_t, op_w, op_h)
            door_world = (op_world[0] + (T - panel_t) / 2.0, op_world[1], op_world[2])

        # Link opening to wall FIRST so placement is relative/synchronized cleanly
        ifcopenshell.api.run("feature.add_feature", model, feature=opening, element=host_wall)
        _set_local_placement(model, opening, *op_world)
        op_rep = _make_extruded_box_rep(model, body_context, *op_dims)
        ifcopenshell.api.run("geometry.assign_representation", model, product=opening, representation=op_rep)

        if op_spec["kind"] == "door":
            door = ifcopenshell.api.run(
                "root.create_entity",
                model,
                ifc_class="IfcDoor",
                predefined_type="DOOR",
                name=op_spec["name"],
            )
            door.OverallWidth = op_w
            door.OverallHeight = op_h
            door.OperationType = "SINGLE_SWING_LEFT"

            ifcopenshell.api.run("spatial.assign_container", model, relating_structure=storey, products=[door])
            ifcopenshell.api.run("feature.add_filling", model, opening=opening, element=door)
            _set_local_placement(model, door, *door_world)
            door_rep = _make_extruded_box_rep(model, body_context, *door_dims)
            ifcopenshell.api.run("geometry.assign_representation", model, product=door, representation=door_rep)

            pset = ifcopenshell.api.run("pset.add_pset", model, product=door, name="Pset_DoorCommon")
            ifcopenshell.api.run(
                "pset.edit_pset",
                model,
                pset=pset,
                properties={
                    "Reference": f"DOOR_{int(op_w)}x{int(op_h)}",
                    "IsExternal": True,
                },
            )

    model.write(str(out_path))
    return out_path


def main() -> int:
    poc_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Generate PoC 1 IFC4 architectural room module.")
    parser.add_argument("--spec", default=str(poc_dir / "spec.json"))
    parser.add_argument("--out-dir", default=str(poc_dir / "outputs"))
    args = parser.parse_args()
    out_file = generate_room_module(args.spec, args.out_dir)
    print(f"Generated IFC4 room module: {out_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
