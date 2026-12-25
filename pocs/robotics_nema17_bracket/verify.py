"""Stage C automated verification runner for PoC 2 (Robotics NEMA-17 Bracket)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from plumb.robotics_verifier import verify_robotics_bracket


def main() -> int:
    poc_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Verify PoC 2 NEMA-17 bracket (STEP + STL + URDF).")
    parser.add_argument("--spec", default=str(poc_dir / "spec.json"))
    parser.add_argument("--step", default=str(poc_dir / "outputs" / "nema17_bracket.step"))
    parser.add_argument("--stl", default=str(poc_dir / "outputs" / "nema17_bracket.stl"))
    parser.add_argument("--urdf", default=str(poc_dir / "outputs" / "nema17_bracket.urdf"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    report = verify_robotics_bracket(
        step_path=args.step,
        spec_path=args.spec,
        stl_path=args.stl,
        urdf_path=args.urdf,
    )
    print(report.to_json() if args.json else report.format_summary())
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
