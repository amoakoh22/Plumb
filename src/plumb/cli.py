"""Command-line interface for Plumb verified CAD/BIM and robotics workflows."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from plumb.bim_verifier import verify_ifc_room_module
from plumb.evals import format_eval_report, run_eval_suite
from plumb.robotics_verifier import verify_robotics_bracket


def _cmd_verify(args: argparse.Namespace) -> int:
    if args.domain == "bim":
        report = verify_ifc_room_module(args.artifact, args.spec)
    elif args.domain == "robotics":
        report = verify_robotics_bracket(
            args.artifact,
            args.spec,
            stl_path=args.stl,
            urdf_path=args.urdf,
        )
    else:
        print(f"Unsupported domain: {args.domain}", file=sys.stderr)
        return 2

    if args.json:
        print(report.to_json())
    else:
        print(report.format_summary())

    if args.report_out:
        out_path = Path(args.report_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(report.to_json() + "\n", encoding="utf-8")

    return 0 if report.passed else 1


def _cmd_eval(args: argparse.Namespace) -> int:
    result = run_eval_suite()
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(format_eval_report(result))

    if args.report_out:
        out_path = Path(args.report_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")

    return 0 if result["passed"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="plumb",
        description="Plumb: Spec-driven, mathematically verified CAD/BIM and robotics CLI.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_verify = sub.add_parser("verify", help="Run Stage C formal verification against an artifact.")
    p_verify.add_argument("--domain", choices=["bim", "robotics"], required=True)
    p_verify.add_argument("--spec", required=True, help="Path to Stage A spec.json")
    p_verify.add_argument("--artifact", required=True, help="Path to generated .ifc or .step file")
    p_verify.add_argument("--stl", default=None, help="Optional downstream .stl mesh (robotics)")
    p_verify.add_argument("--urdf", default=None, help="Optional downstream .urdf model (robotics)")
    p_verify.add_argument("--json", action="store_true", help="Print machine-readable JSON report")
    p_verify.add_argument("--report-out", default=None, help="Write JSON verification report to file")
    p_verify.set_defaults(func=_cmd_verify)

    p_eval = sub.add_parser("eval", help="Run positive & adversarial agent verification eval suite.")
    p_eval.add_argument("--json", action="store_true", help="Print machine-readable JSON report")
    p_eval.add_argument("--report-out", default=None, help="Write JSON eval report to file")
    p_eval.set_defaults(func=_cmd_eval)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
