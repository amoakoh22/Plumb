"""Stage D: Online Reference Benchmark Validation for Plumb (buildingSMART IFC4 + NEMA-17 Catalog)."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from typing import Any

import build123d as bd
import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.validate as ifc_validate
import numpy as np
import trimesh

from plumb.contracts import REPO_ROOT, VerificationReport, load_and_validate_spec
from plumb.robotics_verifier import build_reference_nema17_motor

BUILDINGSMART_IFC4_URL = (
    "https://raw.githubusercontent.com/buildingSMART/Sample-Test-Files/master/"
    "IFC%204.0.2.1%20(IFC%204%20ADD2%20TC1)/ISO%20Spec%20-%20ReferenceView_V1.2/"
    "wall-with-opening-and-window.ifc"
)
CACHE_DIR = REPO_ROOT / "benchmarks" / "cache"


def run_buildingsmart_ifc4_benchmark(offline: bool = False) -> VerificationReport:
    """Download and audit an official buildingSMART IFC4 certification sample file."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cached_ifc = CACHE_DIR / "wall-with-opening-and-window.ifc"

    if not cached_ifc.exists():
        if offline:
            raise FileNotFoundError(f"Offline mode enabled and cached benchmark missing: {cached_ifc}")
        urllib.request.urlretrieve(BUILDINGSMART_IFC4_URL, str(cached_ifc))

    report = VerificationReport(
        domain="benchmark_buildingsmart_ifc4",
        spec_path=BUILDINGSMART_IFC4_URL,
        artifact_path=str(cached_ifc),
    )

    model = ifcopenshell.open(str(cached_ifc))
    report.add("ifc_schema_is_ifc4", model.schema == "IFC4", model.schema, "IFC4")

    vlogger = ifc_validate.json_logger()
    ifc_validate.validate(model, vlogger, express_rules=True)
    errors = list(vlogger.statements)
    report.add(
        "buildingsmart_express_validation",
        len(errors) == 0,
        len(errors),
        0,
        detail="0 EXPRESS schema/rule errors on official buildingSMART sample" if not errors else str(errors[:3]),
    )

    walls = model.by_type("IfcWall")
    openings = model.by_type("IfcOpeningElement")
    windows = model.by_type("IfcWindow")
    report.add(
        "reference_entities_present",
        len(walls) >= 1 and len(openings) >= 1 and len(windows) >= 1,
        {"walls": len(walls), "openings": len(openings), "windows": len(windows)},
        {"walls": ">=1", "openings": ">=1", "windows": ">=1"},
    )

    # Tessellate reference wall via IfcOpenShell geom engine and confirm valid positive-volume geometry
    settings = ifcopenshell.geom.settings()
    settings.set("use-world-coords", True)
    shape = ifcopenshell.geom.create_shape(settings, walls[0])
    verts = np.asarray(shape.geometry.verts, dtype=np.float64).reshape(-1, 3) * 1000.0
    faces = np.asarray(shape.geometry.faces, dtype=np.int64).reshape(-1, 3)
    wall_mesh = trimesh.Trimesh(vertices=verts, faces=faces, process=True)
    bbox = wall_mesh.bounds[1] - wall_mesh.bounds[0]
    report.add(
        "reference_wall_geometry_valid",
        bool(wall_mesh.is_watertight and wall_mesh.volume > 0.0),
        {
            "watertight": bool(wall_mesh.is_watertight),
            "bbox_mm": [round(float(x), 2) for x in bbox],
            "volume_mm3": round(float(wall_mesh.volume), 2),
        },
        {"watertight": True, "volume_mm3": "> 0"},
    )

    report.metadata = {
        "source": "buildingSMART/Sample-Test-Files (IFC 4.0.2.1 ADD2 TC1)",
        "file": cached_ifc.name,
        "entity_count": len(list(model)),
    }
    return report


def run_nema17_catalog_benchmark() -> VerificationReport:
    """Validate PoC 2 STEP bracket against standard NEMA ICS-16 motor lengths (34/40/48/60 mm)."""
    spec_path = REPO_ROOT / "pocs" / "robotics_nema17_bracket" / "spec.json"
    step_path = REPO_ROOT / "pocs" / "robotics_nema17_bracket" / "outputs" / "nema17_bracket.step"

    if not step_path.exists():
        # Auto-generate PoC 2 if outputs were cleaned
        from pocs.robotics_nema17_bracket.generate import generate_nema17_bracket

        generate_nema17_bracket(spec_path, step_path.parent)

    spec = load_and_validate_spec(spec_path, "robotics_spec.schema.json")
    solid = bd.import_step(str(step_path)).solids()[0]

    report = VerificationReport(
        domain="benchmark_nema17_ics16_catalog",
        spec_path=str(spec_path),
        artifact_path=str(step_path),
    )

    catalog_variants = [
        ("NEMA17_Pancake_34mm", 34.0),
        ("NEMA17_Standard_40mm", 40.0),
        ("NEMA17_HighTorque_48mm", 48.0),
        ("NEMA17_ExtraTorque_60mm", 60.0),
    ]
    for variant_name, body_len in catalog_variants:
        variant_spec: dict[str, Any] = json.loads(json.dumps(spec))
        variant_spec["mating_reference_motor"]["body_length_mm"] = body_len
        motor = build_reference_nema17_motor(variant_spec)
        inter = solid.intersect(motor)
        clash_vol = 0.0 if inter is None else float(sum(s.volume for s in inter.solids()))
        report.add(
            f"catalog_fit_{variant_name}",
            clash_vol == 0.0,
            round(clash_vol, 6),
            0.0,
            tolerance="0.0 mm³",
            detail=f"42.3x42.3x{int(body_len)} mm motor envelope + Ø22.0 pilot boss seated flush",
        )

    return report


def run_all_benchmarks(offline: bool = False) -> list[VerificationReport]:
    return [
        run_buildingsmart_ifc4_benchmark(offline=offline),
        run_nema17_catalog_benchmark(),
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Plumb Stage D online reference benchmarks.")
    parser.add_argument("--offline", action="store_true", help="Use cached benchmark files only.")
    parser.add_argument("--json", action="store_true", help="Emit JSON output.")
    args = parser.parse_args()

    reports = run_all_benchmarks(offline=args.offline)
    if args.json:
        print(json.dumps([r.to_dict() for r in reports], indent=2))
    else:
        for r in reports:
            print(r.format_summary())
    return 0 if all(r.passed for r in reports) else 1


if __name__ == "__main__":
    sys.exit(main())
