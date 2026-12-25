"""End-to-end automated verification & adversarial test suite for Plumb."""

from __future__ import annotations

from pathlib import Path

from benchmarks.run_benchmarks import run_nema17_catalog_benchmark
from pocs.arch_room_module.generate import generate_room_module
from pocs.robotics_nema17_bracket.generate import generate_nema17_bracket

from plumb.bim_verifier import verify_ifc_room_module
from plumb.contracts import REPO_ROOT
from plumb.evals import run_eval_suite
from plumb.robotics_verifier import verify_robotics_bracket


def test_poc1_architecture_ifc4_end_to_end(tmp_path: Path) -> None:
    spec_path = REPO_ROOT / "pocs" / "arch_room_module" / "spec.json"
    ifc_path = generate_room_module(spec_path, tmp_path)
    report = verify_ifc_room_module(ifc_path, spec_path)
    assert report.passed, report.format_summary()
    assert report.error_count == 0


def test_poc2_robotics_nema17_end_to_end(tmp_path: Path) -> None:
    spec_path = REPO_ROOT / "pocs" / "robotics_nema17_bracket" / "spec.json"
    paths = generate_nema17_bracket(spec_path, tmp_path)
    report = verify_robotics_bracket(
        step_path=paths["step"],
        spec_path=spec_path,
        stl_path=paths["stl"],
        urdf_path=paths["urdf"],
    )
    assert report.passed, report.format_summary()
    assert report.error_count == 0


def test_nema17_catalog_benchmark() -> None:
    report = run_nema17_catalog_benchmark()
    assert report.passed, report.format_summary()
    assert report.error_count == 0


def test_agent_verification_eval_suite_zero_false_passes() -> None:
    result = run_eval_suite()
    assert result["passed"], result
    assert result["summary"]["false_passes"] == 0
    assert result["summary"]["false_fails"] == 0
    assert result["summary"]["defect_detection_precision"] == 1.0
    assert result["summary"]["defect_detection_recall"] == 1.0
