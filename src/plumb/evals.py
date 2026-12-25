"""Agent Verification & Adversarial Defect Eval Suite for Plumb.

Proves that Plumb's Stage C verification gate has 100% precision and 100% recall:
- Golden parametric specs MUST pass with 0 errors.
- Injected engineering defects (tolerance drift, wall corner clash, missing void,
  undersized pilot bore, colliding gusset, corrupted URDF inertia, missing Pset)
  MUST fail loudly on the exact expected checks.
"""

from __future__ import annotations

import copy
import json
import sys
import tempfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import build123d as bd
import ifcopenshell
import ifcopenshell.api

from plumb.bim_verifier import verify_ifc_room_module
from plumb.contracts import REPO_ROOT
from plumb.robotics_verifier import verify_robotics_bracket

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


@dataclass(frozen=True)
class EvalCaseResult:
    case_id: str
    domain: str
    expected_pass: bool
    actual_pass: bool
    expected_failed_checks: list[str]
    actual_failed_checks: list[str]
    eval_correct: bool
    detail: str = ""


def _run_bim_evals(tmp_root: Path) -> list[EvalCaseResult]:
    from pocs.arch_room_module.generate import generate_room_module

    spec_src = REPO_ROOT / "pocs" / "arch_room_module" / "spec.json"
    base_spec = json.loads(spec_src.read_text(encoding="utf-8"))
    results: list[EvalCaseResult] = []

    # 1. Golden valid BIM room module
    out_gold = tmp_root / "bim_golden"
    ifc_gold = generate_room_module(spec_src, out_gold)
    rep_gold = verify_ifc_room_module(ifc_gold, spec_src)
    failed = [c.name for c in rep_gold.checks if not c.passed]
    results.append(
        EvalCaseResult(
            case_id="bim_golden_valid",
            domain="architecture_bim",
            expected_pass=True,
            actual_pass=rep_gold.passed,
            expected_failed_checks=[],
            actual_failed_checks=failed,
            eval_correct=rep_gold.passed,
            detail=f"{len(rep_gold.checks) - rep_gold.error_count}/{len(rep_gold.checks)} checks passed",
        )
    )

    # 2. Adversarial: Wall corner overlap (+50 mm shift of WestWall into SouthWall)
    out_overlap = tmp_root / "bim_overlap"
    ifc_overlap = generate_room_module(spec_src, out_overlap)
    model = ifcopenshell.open(str(ifc_overlap))
    west_wall = next(w for w in model.by_type("IfcWall") if w.Name == "WestWall")
    # Shift WestWall Y placement from 200 mm -> 150 mm (50 mm clash into SouthWall)
    west_wall.ObjectPlacement.RelativePlacement.Location.Coordinates = (0.0, 150.0, 0.0)
    model.write(str(ifc_overlap))
    rep_ov = verify_ifc_room_module(ifc_overlap, spec_src)
    failed_ov = [c.name for c in rep_ov.checks if not c.passed]
    exp_ov = ["structural_pairwise_clash_free"]
    results.append(
        EvalCaseResult(
            case_id="bim_adv_wall_corner_clash",
            domain="architecture_bim",
            expected_pass=False,
            actual_pass=rep_ov.passed,
            expected_failed_checks=exp_ov,
            actual_failed_checks=failed_ov,
            eval_correct=(not rep_ov.passed) and all(e in failed_ov for e in exp_ov),
            detail="Injected 50 mm WestWall/SouthWall overlap",
        )
    )

    # 3. Adversarial: Remove IfcRelVoidsElement so door leaf collides with un-voided wall
    out_novoid = tmp_root / "bim_novoid"
    ifc_novoid = generate_room_module(spec_src, out_novoid)
    model = ifcopenshell.open(str(ifc_novoid))
    for rel in list(model.by_type("IfcRelVoidsElement")):
        model.remove(rel)
    model.write(str(ifc_novoid))
    rep_nv = verify_ifc_room_module(ifc_novoid, spec_src)
    failed_nv = [c.name for c in rep_nv.checks if not c.passed]
    exp_nv = ["opening_void_and_fill_relationships", "wall_net_volume_SouthWall", "door_host_wall_clash_free"]
    results.append(
        EvalCaseResult(
            case_id="bim_adv_missing_door_void",
            domain="architecture_bim",
            expected_pass=False,
            actual_pass=rep_nv.passed,
            expected_failed_checks=exp_nv,
            actual_failed_checks=failed_nv,
            eval_correct=(not rep_nv.passed) and all(e in failed_nv for e in exp_nv),
            detail="Removed IfcRelVoidsElement from SouthWall",
        )
    )

    # 4. Adversarial: Wall thickness drift (+5 mm over spec)
    out_drift = tmp_root / "bim_drift"
    out_drift.mkdir(parents=True, exist_ok=True)
    drifted_spec = copy.deepcopy(base_spec)
    drifted_spec["room"]["wall_thickness_mm"] = 205.0
    drifted_spec_path = out_drift / "drifted_spec.json"
    drifted_spec_path.write_text(json.dumps(drifted_spec), encoding="utf-8")
    ifc_drift = generate_room_module(drifted_spec_path, out_drift)
    # Verify the drifted model against the ORIGINAL contract spec_src
    rep_dr = verify_ifc_room_module(ifc_drift, spec_src)
    failed_dr = [c.name for c in rep_dr.checks if not c.passed]
    exp_dr = ["wall_dimensions_SouthWall", "wall_dimensions_NorthWall"]
    results.append(
        EvalCaseResult(
            case_id="bim_adv_wall_thickness_drift_5mm",
            domain="architecture_bim",
            expected_pass=False,
            actual_pass=rep_dr.passed,
            expected_failed_checks=exp_dr,
            actual_failed_checks=failed_dr,
            eval_correct=(not rep_dr.passed) and all(e in failed_dr for e in exp_dr),
            detail="Generated 205 mm walls against 200 mm spec contract",
        )
    )

    # 5. Adversarial: Missing required Pset_WallCommon
    out_pset = tmp_root / "bim_pset"
    ifc_pset = generate_room_module(spec_src, out_pset)
    model = ifcopenshell.open(str(ifc_pset))
    for pset in list(model.by_type("IfcPropertySet")):
        if pset.Name == "Pset_WallCommon":
            ifcopenshell.api.run("pset.remove_pset", model, product=model.by_type("IfcWall")[0], pset=pset)
            break
    model.write(str(ifc_pset))
    rep_ps = verify_ifc_room_module(ifc_pset, spec_src)
    failed_ps = [c.name for c in rep_ps.checks if not c.passed]
    exp_ps = ["required_property_sets_present"]
    results.append(
        EvalCaseResult(
            case_id="bim_adv_missing_pset_wall_common",
            domain="architecture_bim",
            expected_pass=False,
            actual_pass=rep_ps.passed,
            expected_failed_checks=exp_ps,
            actual_failed_checks=failed_ps,
            eval_correct=(not rep_ps.passed) and all(e in failed_ps for e in exp_ps),
            detail="Stripped Pset_WallCommon from a wall",
        )
    )

    return results


def _run_robotics_evals(tmp_root: Path) -> list[EvalCaseResult]:
    from pocs.robotics_nema17_bracket.generate import (
        build_nema17_bracket_solid,
        generate_nema17_bracket,
    )

    spec_src = REPO_ROOT / "pocs" / "robotics_nema17_bracket" / "spec.json"
    base_spec = json.loads(spec_src.read_text(encoding="utf-8"))
    results: list[EvalCaseResult] = []

    # 6. Golden valid NEMA-17 bracket
    out_gold = tmp_root / "rob_golden"
    paths = generate_nema17_bracket(spec_src, out_gold)
    rep_gold = verify_robotics_bracket(paths["step"], spec_src, paths["stl"], paths["urdf"])
    failed_gold = [c.name for c in rep_gold.checks if not c.passed]
    results.append(
        EvalCaseResult(
            case_id="robotics_golden_valid",
            domain="robotics_mechanical",
            expected_pass=True,
            actual_pass=rep_gold.passed,
            expected_failed_checks=[],
            actual_failed_checks=failed_gold,
            eval_correct=rep_gold.passed,
            detail=f"{len(rep_gold.checks) - rep_gold.error_count}/{len(rep_gold.checks)} checks passed",
        )
    )

    # 7. Adversarial: Bolt spacing off by +0.05 mm (exceeds ±0.01 mm tolerance)
    out_shift = tmp_root / "rob_bolt_shift"
    out_shift.mkdir(parents=True, exist_ok=True)
    bad_spec = copy.deepcopy(base_spec)
    bad_spec["motor_interface"]["bolt_spacing_mm"] = 31.05
    bad_spec_path = out_shift / "bad_spec.json"
    bad_spec_path.write_text(json.dumps(bad_spec), encoding="utf-8")
    p_shift = generate_nema17_bracket(bad_spec_path, out_shift)
    rep_sh = verify_robotics_bracket(p_shift["step"], spec_src, p_shift["stl"], p_shift["urdf"])
    failed_sh = [c.name for c in rep_sh.checks if not c.passed]
    exp_sh = ["nema17_bolt_pattern_spacing"]
    results.append(
        EvalCaseResult(
            case_id="robotics_adv_bolt_spacing_drift_0_05mm",
            domain="robotics_mechanical",
            expected_pass=False,
            actual_pass=rep_sh.passed,
            expected_failed_checks=exp_sh,
            actual_failed_checks=failed_sh,
            eval_correct=(not rep_sh.passed) and all(e in failed_sh for e in exp_sh),
            detail="Generated 31.05 mm bolt spacing against 31.00 ±0.01 mm contract",
        )
    )

    # 8. Adversarial: Undersized pilot bore (Ø21.50 mm vs Ø22.00 mm motor boss -> clashes!)
    out_pilot = tmp_root / "rob_undersized_pilot"
    out_pilot.mkdir(parents=True, exist_ok=True)
    bad_pilot = copy.deepcopy(base_spec)
    bad_pilot["motor_interface"]["pilot_bore_diameter_mm"] = 21.50
    bad_pilot_path = out_pilot / "bad_pilot.json"
    bad_pilot_path.write_text(json.dumps(bad_pilot), encoding="utf-8")
    p_pi = generate_nema17_bracket(bad_pilot_path, out_pilot)
    rep_pi = verify_robotics_bracket(p_pi["step"], spec_src, p_pi["stl"], p_pi["urdf"])
    failed_pi = [c.name for c in rep_pi.checks if not c.passed]
    exp_pi = ["nema17_pilot_bore_diameter", "nema17_mating_motor_clash_free"]
    results.append(
        EvalCaseResult(
            case_id="robotics_adv_undersized_pilot_motor_clash",
            domain="robotics_mechanical",
            expected_pass=False,
            actual_pass=rep_pi.passed,
            expected_failed_checks=exp_pi,
            actual_failed_checks=failed_pi,
            eval_correct=(not rep_pi.passed) and all(e in failed_pi for e in exp_pi),
            detail="Pilot bore Ø21.50 mm collides with Ø22.00 mm NEMA-17 boss",
        )
    )

    # 9. Adversarial: Over-thickened gussets (6.0 mm) intruding into 42.3 mm motor envelope
    out_gus = tmp_root / "rob_gusset_clash"
    out_gus.mkdir(parents=True, exist_ok=True)
    bad_gus = copy.deepcopy(base_spec)
    bad_gus["geometry"]["gusset_thickness_mm"] = 6.0
    solid_gus = build_nema17_bracket_solid(bad_gus)
    step_gus = out_gus / "gusset_clash.step"
    bd.export_step(solid_gus, str(step_gus), unit=bd.Unit.MM)
    rep_gu = verify_robotics_bracket(step_gus, spec_src)
    failed_gu = [c.name for c in rep_gu.checks if not c.passed]
    exp_gu = ["nema17_mating_motor_clash_free"]
    results.append(
        EvalCaseResult(
            case_id="robotics_adv_gusset_intrudes_motor_envelope",
            domain="robotics_mechanical",
            expected_pass=False,
            actual_pass=rep_gu.passed,
            expected_failed_checks=exp_gu,
            actual_failed_checks=failed_gu,
            eval_correct=(not rep_gu.passed) and all(e in failed_gu for e in exp_gu),
            detail="6.0 mm gussets intrude into 42.3 mm NEMA-17 motor body",
        )
    )

    # 10. Adversarial: Corrupted negative inertia in URDF rejected by MuJoCo
    out_urdf = tmp_root / "rob_bad_urdf"
    p_urdf = generate_nema17_bracket(spec_src, out_urdf)
    corrupted = p_urdf["urdf"].read_text(encoding="utf-8").replace('ixx="', 'ixx="-')
    p_urdf["urdf"].write_text(corrupted, encoding="utf-8")
    rep_ur = verify_robotics_bracket(p_urdf["step"], spec_src, p_urdf["stl"], p_urdf["urdf"])
    failed_ur = [c.name for c in rep_ur.checks if not c.passed]
    exp_ur = ["mujoco_urdf_compile_and_physics"]
    results.append(
        EvalCaseResult(
            case_id="robotics_adv_corrupted_negative_inertia_urdf",
            domain="robotics_mechanical",
            expected_pass=False,
            actual_pass=rep_ur.passed,
            expected_failed_checks=exp_ur,
            actual_failed_checks=failed_ur,
            eval_correct=(not rep_ur.passed) and all(e in failed_ur for e in exp_ur),
            detail="Injected negative ixx into URDF inertial block",
        )
    )

    return results


def run_eval_suite() -> dict[str, Any]:
    """Execute full positive + adversarial eval suite and compute accuracy/precision/recall."""
    with tempfile.TemporaryDirectory(prefix="plumb_evals_") as td:
        tmp_root = Path(td)
        cases = _run_bim_evals(tmp_root) + _run_robotics_evals(tmp_root)

    total = len(cases)
    correct = sum(1 for c in cases if c.eval_correct)
    false_passes = sum(1 for c in cases if (not c.expected_pass) and c.actual_pass)
    false_fails = sum(1 for c in cases if c.expected_pass and (not c.actual_pass))

    # Defect detection precision/recall (positive class = "defect detected")
    tp = sum(1 for c in cases if (not c.expected_pass) and (not c.actual_pass))
    fp = false_fails
    fn = false_passes
    precision = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0

    return {
        "suite": "plumb_verification_gate_evals",
        "version": "1.0.0",
        "passed": correct == total and false_passes == 0 and false_fails == 0,
        "summary": {
            "total_cases": total,
            "eval_correct": correct,
            "false_passes": false_passes,
            "false_fails": false_fails,
            "defect_detection_precision": round(precision, 4),
            "defect_detection_recall": round(recall, 4),
        },
        "cases": [asdict(c) for c in cases],
    }


def format_eval_report(summary: dict[str, Any]) -> str:
    status = "PASS" if summary["passed"] else "FAIL"
    s = summary["summary"]
    lines = [
        f"=== PLUMB AGENT VERIFICATION EVAL SUITE [{status}] ===",
        f"Cases: {s['eval_correct']}/{s['total_cases']} correct | "
        f"False Passes: {s['false_passes']} | False Fails: {s['false_fails']} | "
        f"Defect Precision: {s['defect_detection_precision']*100:.1f}% | "
        f"Defect Recall: {s['defect_detection_recall']*100:.1f}%",
        "-" * 78,
    ]
    for c in summary["cases"]:
        mark = "OK  " if c["eval_correct"] else "FAIL"
        exp_lbl = "SHOULD_PASS" if c["expected_pass"] else "SHOULD_FAIL"
        act_lbl = "PASSED" if c["actual_pass"] else "FAILED"
        lines.append(
            f"[{mark}] {c['case_id']} ({exp_lbl} -> {act_lbl}) -- {c['detail']}"
        )
        if not c["eval_correct"]:
            lines.append(
                f"       expected_failed={c['expected_failed_checks']} actual_failed={c['actual_failed_checks']}"
            )
    lines.append("-" * 78)
    return "\n".join(lines)
