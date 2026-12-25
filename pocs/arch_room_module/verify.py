"""Stage C automated verification runner for PoC 1 (Architecture IFC4 Room Module)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from plumb.bim_verifier import verify_ifc_room_module


def main() -> int:
    poc_dir = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="Verify PoC 1 IFC4 architectural room module.")
    parser.add_argument("--spec", default=str(poc_dir / "spec.json"))
    parser.add_argument("--ifc", default=str(poc_dir / "outputs" / "room_module.ifc"))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    report = verify_ifc_room_module(args.ifc, args.spec)
    print(report.to_json() if args.json else report.format_summary())
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
